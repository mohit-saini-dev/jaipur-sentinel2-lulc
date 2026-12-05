import json
import struct
import zlib
from pathlib import Path

import numpy as np
import requests
import planetary_computer as pc
from pystac_client import Client
from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform as shapely_transform
from PIL import Image, ImageDraw

GEOJSON = Path("outputs/exploration/nov24_dark_notveg_clusters.geojson")
OUT = Path("outputs/exploration/nov24_context_images_v2")

ITEMS = {
    "REK": "S2B_MSIL2A_20241124T053049_R105_T43REK_20241124T075059",
    "REL": "S2B_MSIL2A_20241124T053049_R105_T43REL_20241124T075059",
    "RFK": "S2B_MSIL2A_20241124T053049_R105_T43RFK_20241124T075059",
    "RFL": "S2B_MSIL2A_20241124T053049_R105_T43RFL_20241124T075059",
}

ORIGINS = {
    "REK": (499980.0, 3000000.0),
    "REL": (499980.0, 3100020.0),
    "RFK": (600000.0, 3000000.0),
    "RFL": (600000.0, 3100020.0),
}

TILE = 512
RASTER = 10980
BITS = 15
EXPECTED_BYTES = TILE * TILE * BITS // 8
PATCH_METRES = 1200
PIXELS = PATCH_METRES // 10

session = requests.Session()
session.headers.update({"User-Agent": "Jaipur-Sentinel2-LULC-visual-audit/1.0"})
layouts = {}
tile_cache = {}
asset_urls = {}

def parse_values(header, entry):
    if len(entry) != 12:
        raise ValueError("Incomplete TIFF IFD entry")

    tag, typ, count = struct.unpack("<HHI", entry[:8])
    field = entry[8:12]
    sizes = {1: 1, 3: 2, 4: 4}

    if typ not in sizes:
        raise ValueError(f"Unsupported TIFF field type {typ}, tag {tag}")
    if count < 1:
        raise ValueError(f"Invalid TIFF value count {count}, tag {tag}")

    size = sizes[typ] * count

    if size <= 4:
        raw = field[:size]
    else:
        offset = struct.unpack("<I", field)[0]
        end = offset + size
        if offset < 0 or end > len(header):
            raise ValueError(
                f"TIFF tag {tag}: value range {offset}-{end} "
                f"exceeds downloaded header ({len(header)} bytes)"
            )
        raw = header[offset:end]

    if len(raw) != size:
        raise ValueError(f"TIFF tag {tag}: incomplete value data")

    fmt = {1: "B", 3: "H", 4: "I"}[typ]
    return list(struct.unpack("<" + fmt * count, raw))

def get_layout(granule, band):
    key = (granule, band)
    if key in layouts:
        return layouts[key]

    response = session.get(
        asset_urls[key],
        headers={"Range": "bytes=0-65535", "Accept-Encoding": "identity"},
        timeout=60,
    )
    response.raise_for_status()

    if response.status_code != 206:
        raise RuntimeError(
            f"{granule} {band}: expected HTTP 206, got {response.status_code}"
        )

    content_range = response.headers.get("Content-Range", "")
    if not content_range.startswith("bytes 0-65535/"):
        raise RuntimeError(
            f"{granule} {band}: unexpected Content-Range: {content_range}"
        )

    header = response.content
    if len(header) != 65536:
        raise RuntimeError(
            f"{granule} {band}: expected 65536 header bytes, got {len(header)}"
        )

    if header[:2] != b"II" or struct.unpack("<H", header[2:4])[0] != 42:
        raise ValueError(f"{granule} {band}: unsupported TIFF header")

    ifd = struct.unpack("<I", header[4:8])[0]
    if ifd + 2 > len(header):
        raise ValueError(f"{granule} {band}: IFD offset outside downloaded header")

    count = struct.unpack("<H", header[ifd:ifd + 2])[0]
    if ifd + 2 + count * 12 + 4 > len(header):
        raise ValueError(f"{granule} {band}: truncated TIFF IFD")

    tags = {}
    pos = ifd + 2
    needed = {256, 257, 258, 259, 277, 284, 317, 322, 323, 324, 325, 339}

    for _ in range(count):
        entry = header[pos:pos + 12]
        tag = struct.unpack("<H", entry[:2])[0]
        if tag in needed:
            tags[tag] = parse_values(header, entry)
        pos += 12

    missing = needed - tags.keys()
    if missing:
        raise ValueError(f"{granule} {band}: missing TIFF tags {sorted(missing)}")

    layout = {
        "width": tags[256][0],
        "height": tags[257][0],
        "bits": tags[258][0],
        "compression": tags[259][0],
        "samples": tags[277][0],
        "planar": tags[284][0],
        "predictor": tags[317][0],
        "tile_width": tags[322][0],
        "tile_height": tags[323][0],
        "offsets": tags[324],
        "bytecounts": tags[325],
        "sample_format": tags[339][0],
    }

    checks = (
        layout["width"] == RASTER
        and layout["height"] == RASTER
        and layout["bits"] == BITS
        and layout["compression"] == 8
        and layout["samples"] == 1
        and layout["planar"] == 1
        and layout["predictor"] == 1
        and layout["tile_width"] == TILE
        and layout["tile_height"] == TILE
        and layout["sample_format"] == 1
        and len(layout["offsets"]) == 484
        and len(layout["bytecounts"]) == 484
    )
    if not checks:
        raise ValueError(f"Unexpected TIFF layout for {granule} {band}: {layout}")

    layouts[key] = layout
    return layout


def decode_tile(granule, band, tile_index):
    key = (granule, band, tile_index)
    if key in tile_cache:
        return tile_cache[key]

    layout = get_layout(granule, band)
    offset = layout["offsets"][tile_index]
    bytecount = layout["bytecounts"][tile_index]
    end = offset + bytecount - 1

    response = session.get(
        asset_urls[(granule, band)],
        headers={
            "Range": f"bytes={offset}-{end}",
            "Accept-Encoding": "identity",
        },
        timeout=60,
    )
    response.raise_for_status()

    if response.status_code != 206:
        raise RuntimeError(
            f"{granule} {band} tile {tile_index}: "
            f"expected HTTP 206, got {response.status_code}"
        )

    content_range = response.headers.get("Content-Range", "")
    if not content_range.startswith(f"bytes {offset}-{end}/"):
        raise RuntimeError(
            f"{granule} {band} tile {tile_index}: "
            f"unexpected Content-Range: {content_range}"
        )

    payload = response.content
    if len(payload) != bytecount:
        raise RuntimeError(
            f"{granule} {band} tile {tile_index}: "
            f"expected {bytecount}, received {len(payload)} bytes"
        )

    try:
        raw = zlib.decompress(payload)
    except zlib.error:
        raw = zlib.decompress(payload, -15)

    if len(raw) != EXPECTED_BYTES:
        raise RuntimeError(
            f"{granule} {band} tile {tile_index}: "
            f"decoded {len(raw)} bytes; expected {EXPECTED_BYTES}"
        )

    bits = np.unpackbits(
        np.frombuffer(raw, dtype=np.uint8), bitorder="big"
    ).reshape(-1, 15)
    weights = 1 << np.arange(14, -1, -1, dtype=np.uint32)
    values = (bits @ weights).astype(np.uint16).reshape(TILE, TILE)

    tile_cache[key] = values
    return values


def read_patch(granule, band, left, top):
    gx, gy = ORIGINS[granule]

    col0 = int(round((left - gx) / 10.0))
    row0 = int(round((gy - top) / 10.0))
    col1 = col0 + PIXELS
    row1 = row0 + PIXELS

    if col0 < 0 or row0 < 0 or col1 > RASTER or row1 > RASTER:
        raise ValueError(f"Patch outside {granule} raster bounds")

    output = np.zeros((PIXELS, PIXELS), dtype=np.uint16)

    first_tile_row = row0 // TILE
    last_tile_row = (row1 - 1) // TILE
    first_tile_col = col0 // TILE
    last_tile_col = (col1 - 1) // TILE

    for tr in range(first_tile_row, last_tile_row + 1):
        for tc in range(first_tile_col, last_tile_col + 1):
            index = tr * 22 + tc
            tile = decode_tile(granule, band, index)

            global_r0 = tr * TILE
            global_c0 = tc * TILE

            src_r0 = max(row0, global_r0) - global_r0
            src_c0 = max(col0, global_c0) - global_c0
            src_r1 = min(row1, global_r0 + TILE) - global_r0
            src_c1 = min(col1, global_c0 + TILE) - global_c0

            dst_r0 = max(row0, global_r0) - row0
            dst_c0 = max(col0, global_c0) - col0
            dst_r1 = dst_r0 + (src_r1 - src_r0)
            dst_c1 = dst_c0 + (src_c1 - src_c0)

            output[dst_r0:dst_r1, dst_c0:dst_c1] = tile[
                src_r0:src_r1, src_c0:src_c1
            ]

    return output

def stretch_band(array):
    valid = array[array > 0]
    if valid.size == 0:
        raise RuntimeError("Band patch contains no valid pixels")

    low, high = np.percentile(valid, [2, 98])
    if high <= low:
        raise RuntimeError("Invalid display stretch")

    scaled = np.clip((array.astype(np.float32) - low) / (high - low), 0, 1)
    scaled = np.power(scaled, 0.9)
    return (scaled * 255).astype(np.uint8), float(low), float(high)

def choose_granule(easting, northing, preferred):
    half = PATCH_METRES / 2
    left, right = easting - half, easting + half
    bottom, top = northing - half, northing + half

    order = [preferred] + [name for name in ITEMS if name != preferred]

    for name in order:
        gx, gy = ORIGINS[name]
        if (
            left >= gx
            and right <= gx + RASTER * 10
            and top <= gy
            and bottom >= gy - RASTER * 10
        ):
            return name

    raise RuntimeError(
        "No single Sentinel-2 granule contains the full 1.2 km context patch. "
        "We need a multi-tile mosaic for this location."
    )

def main():
    if not GEOJSON.is_file():
        raise FileNotFoundError(GEOJSON)

    OUT.mkdir(parents=True, exist_ok=True)

    with GEOJSON.open("r", encoding="utf-8-sig") as f:
        data = json.load(f)

    to_utm = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True)
    to_wgs = Transformer.from_crs("EPSG:32643", "EPSG:4326", always_xy=True)

    targets = [
        {
            "name": "largest_126px",
            "lon": 76.0869087,
            "lat": 27.2046667,
            "pixels": 126,
            "preferred": "RFL",
        },
        {
            "name": "repeated_99px",
            "lon": 76.0125176,
            "lat": 27.1183176,
            "pixels": 99,
            "preferred": "REK",
        },
    ]

    print("=== FINDING TARGET CLUSTERS ===")
    selected = []

    for target in targets:
        matches = []
        for feature in data["features"]:
            geom = shape(feature["geometry"])
            centre = geom.centroid
            distance = (
                (centre.x - target["lon"]) ** 2
                + (centre.y - target["lat"]) ** 2
            ) ** 0.5
            if distance < 0.0005 and feature["properties"]["pixel_count"] == target["pixels"]:
                matches.append((distance, feature))

        if not matches:
            raise RuntimeError(f"Could not find target cluster: {target['name']}")

        feature = min(matches, key=lambda x: x[0])[1]
        target["feature"] = feature
        selected.append(target)

        p = feature["properties"]
        print(
            f'{target["name"]}: {p["overlap_pair"]}, {p["zone"]}, '
            f'{p["transition"]}, {p["pixel_count"]} pixels'
        )

    print("\n=== OPENING NOVEMBER 24 SENTINEL-2 ASSETS ===")
    catalog = Client.open("https://planetarycomputer.microsoft.com/api/stac/v1")

    for granule, item_id in ITEMS.items():
        item = next(
            catalog.search(
                collections=["sentinel-2-l2a"], ids=[item_id]
            ).items(),
            None,
        )
        if item is None:
            raise RuntimeError(f"STAC item not found: {item_id}")

        for band in ("B04", "B03", "B02"):
            asset_urls[(granule, band)] = pc.sign_url(item.assets[band].href)

    for target in selected:
        feature = target["feature"]
        geom_wgs = shape(feature["geometry"])
        centre = geom_wgs.centroid
        easting, northing = to_utm.transform(centre.x, centre.y)

        granule = choose_granule(
            easting, northing, target["preferred"]
        )

        left = easting - PATCH_METRES / 2
        top = northing + PATCH_METRES / 2

        print(f"\n=== {target['name']} ===")
        print(f"Using granule: {granule}")
        print("Reading B04, B03, B02 10 m image patches...")

        bands = {}
        stretches = {}
        for band in ("B04", "B03", "B02"):
            bands[band] = read_patch(granule, band, left, top)
            _, low, high = stretch_band(bands[band])
            stretches[band] = (low, high)
            print(
                f"  {band}: {bands[band].shape}, "
                f"display stretch {low:.0f}–{high:.0f}"
            )

        red, _, _ = stretch_band(bands["B04"])
        green, _, _ = stretch_band(bands["B03"])
        blue, _, _ = stretch_band(bands["B02"])

        rgb = np.stack([red, green, blue], axis=-1)
        image = Image.fromarray(rgb, mode="RGB").convert("RGBA")

        geom_utm = shapely_transform(to_utm.transform, geom_wgs)
        draw = ImageDraw.Draw(image, "RGBA")

        def to_pixel(x, y):
            return (
                (x - left) / 10.0,
                (top - y) / 10.0,
            )

        polygons = (
            [geom_utm]
            if geom_utm.geom_type == "Polygon"
            else list(geom_utm.geoms)
        )

        for polygon in polygons:
            exterior = [to_pixel(x, y) for x, y in polygon.exterior.coords]
            draw.polygon(exterior, fill=(0, 220, 255, 55))
            draw.line(exterior, fill=(255, 230, 0, 255), width=2)

        p = feature["properties"]
        title = (
            f'{target["name"]} | {p["overlap_pair"]} | '
            f'{p["transition"]} | {p["pixel_count"]} pixels'
        )

        final = Image.new("RGB", (PIXELS, PIXELS + 28), (25, 25, 25))
        final.paste(image.convert("RGB"), (0, 28))
        ImageDraw.Draw(final).text((6, 7), title, fill="white")

        output = OUT / f'nov24_{target["name"]}_true_colour_overlay.png'
        final.save(output)

        print(f"Saved: {output}")
        print(f"Cluster centroid: {centre.x:.7f}, {centre.y:.7f}")
        print(f"Image dimensions: {PIXELS} x {PIXELS} pixels")
        print("Yellow outline / cyan tint = SCL disagreement footprint")

    print("\n=== EXPORT COMPLETE ===")

if __name__ == "__main__":
    main()
