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
OUT = Path("outputs/exploration/nov24_repeated_99px_comparison")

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
    """
    Read a fixed-size patch from one granule.
    Pixels outside that granule's raster coverage remain zero (NoData).
    """
    gx, gy = ORIGINS[granule]

    col0 = int(round((left - gx) / 10.0))
    row0 = int(round((gy - top) / 10.0))
    col1 = col0 + PIXELS
    row1 = row0 + PIXELS

    output = np.zeros((PIXELS, PIXELS), dtype=np.uint16)

    # Clip the requested window to the source raster.
    src_col0 = max(0, col0)
    src_row0 = max(0, row0)
    src_col1 = min(RASTER, col1)
    src_row1 = min(RASTER, row1)

    # No spatial intersection: return an all-NoData patch.
    if src_col0 >= src_col1 or src_row0 >= src_row1:
        return output

    # Destination position of the valid source intersection.
    dst_col0 = src_col0 - col0
    dst_row0 = src_row0 - row0
    dst_col1 = dst_col0 + (src_col1 - src_col0)
    dst_row1 = dst_row0 + (src_row1 - src_row0)

    first_tile_row = src_row0 // TILE
    last_tile_row = (src_row1 - 1) // TILE
    first_tile_col = src_col0 // TILE
    last_tile_col = (src_col1 - 1) // TILE

    for tr in range(first_tile_row, last_tile_row + 1):
        for tc in range(first_tile_col, last_tile_col + 1):
            index = tr * 22 + tc
            tile = decode_tile(granule, band, index)

            global_r0 = tr * TILE
            global_c0 = tc * TILE

            r0 = max(src_row0, global_r0)
            c0 = max(src_col0, global_c0)
            r1 = min(src_row1, global_r0 + TILE)
            c1 = min(src_col1, global_c0 + TILE)

            src_r0 = r0 - global_r0
            src_c0 = c0 - global_c0
            src_r1 = r1 - global_r0
            src_c1 = c1 - global_c0

            out_r0 = r0 - row0
            out_c0 = c0 - col0
            out_r1 = out_r0 + (r1 - r0)
            out_c1 = out_c0 + (c1 - c0)

            output[out_r0:out_r1, out_c0:out_c1] = tile[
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

    to_utm = Transformer.from_crs(
        "EPSG:4326", "EPSG:32643", always_xy=True
    )

    # Find the exact repeated 99-pixel cluster.
    target_lon = 76.0125176
    target_lat = 27.1183176
    matches = []

    for feature in data["features"]:
        if feature["properties"].get("pixel_count") != 99:
            continue

        geom = shape(feature["geometry"])
        centre = geom.centroid
        distance = (
            (centre.x - target_lon) ** 2
            + (centre.y - target_lat) ** 2
        ) ** 0.5

        if distance < 0.0005:
            matches.append((distance, feature))

    if not matches:
        raise RuntimeError("Could not find the repeated 99-pixel cluster")

    feature = min(matches, key=lambda item: item[0])[1]
    geom_wgs = shape(feature["geometry"])
    centre = geom_wgs.centroid
    geom_utm = shapely_transform(to_utm.transform, geom_wgs)

    easting, northing = to_utm.transform(centre.x, centre.y)
    left = easting - PATCH_METRES / 2
    top = northing + PATCH_METRES / 2

    print("=== REPEATED 99-PIXEL CLUSTER ===")
    print(f"Centroid: {centre.x:.7f}, {centre.y:.7f}")
    print(f"UTM centre: {easting:.2f}, {northing:.2f}")
    print(f"Context: {PATCH_METRES} m x {PATCH_METRES} m")
    print(f"Image: {PIXELS} x {PIXELS} pixels")
    print(f"Cluster properties: {feature['properties']}")

    # Load all four bands from all four 24 November granules.
    bands_to_read = ("B02", "B03", "B04", "B08")
    print("\n=== OPENING SENTINEL-2 ASSETS ===")

    catalog = Client.open(
        "https://planetarycomputer.microsoft.com/api/stac/v1"
    )

    for granule, item_id in ITEMS.items():
        item = next(
            catalog.search(
                collections=["sentinel-2-l2a"],
                ids=[item_id],
            ).items(),
            None,
        )

        if item is None:
            raise RuntimeError(f"STAC item not found: {item_id}")

        for band in bands_to_read:
            asset_urls[(granule, band)] = pc.sign_url(
                item.assets[band].href
            )

        print(f"  {granule}: assets ready")

    # Read the same geographic window from every granule.
    patches = {}

    print("\n=== READING IDENTICAL PATCHES ===")
    for granule in ITEMS:
        patches[granule] = {}

        for band in bands_to_read:
            array = read_patch(granule, band, left, top)
            patches[granule][band] = array

            valid_count = int(np.count_nonzero(array > 0))
            total_count = array.size
            print(
                f"  {granule} {band}: "
                f"{valid_count}/{total_count} valid pixels"
            )

    # Calculate one shared 2nd–98th percentile stretch per band.
    # Zero values are NoData and are deliberately excluded.
    print("\n=== CALCULATING SHARED BAND STRETCHES ===")
    stretches = {}

    for band in bands_to_read:
        valid_arrays = [
            patches[granule][band][patches[granule][band] > 0]
            for granule in ITEMS
        ]
        valid_values = np.concatenate(valid_arrays)

        if valid_values.size == 0:
            raise RuntimeError(f"No valid pixels found for {band}")

        low, high = np.percentile(valid_values, [2, 98])

        if high <= low:
            raise RuntimeError(f"Invalid shared stretch for {band}")

        stretches[band] = (float(low), float(high))
        print(f"  {band}: {low:.1f}–{high:.1f}")

    def apply_shared_stretch(array, band):
        low, high = stretches[band]
        scaled = np.clip(
            (array.astype(np.float32) - low) / (high - low),
            0,
            1,
        )
        scaled = np.power(scaled, 0.9)
        return (scaled * 255).astype(np.uint8)

    # Convert the same polygon geometry to image coordinates.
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

    polygon_coordinates = []
    for polygon in polygons:
        polygon_coordinates.append(
            [to_pixel(x, y) for x, y in polygon.exterior.coords]
        )

    def make_panel(granule, composite_name, channel_bands):
        channels = [
            apply_shared_stretch(
                patches[granule][band], band
            )
            for band in channel_bands
        ]

        rgb = np.stack(channels, axis=-1)

        # A pixel is displayable only when all three channels are valid.
        valid_mask = np.ones((PIXELS, PIXELS), dtype=bool)
        for band in channel_bands:
            valid_mask &= patches[granule][band] > 0

        # Give NoData a distinctive grey diagonal-hatch appearance.
        for row in range(PIXELS):
            for col in range(PIXELS):
                if not valid_mask[row, col]:
                    if (row + col) % 10 < 2:
                        rgb[row, col] = (145, 145, 145)
                    else:
                        rgb[row, col] = (55, 55, 55)

        image = Image.fromarray(rgb, mode="RGB").convert("RGBA")

        # Add a consistent translucent footprint overlay.
        overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
        overlay_draw = ImageDraw.Draw(overlay)

        for coordinates in polygon_coordinates:
            overlay_draw.polygon(
                coordinates,
                fill=(0, 220, 255, 48),
            )

        image = Image.alpha_composite(image, overlay)
        draw = ImageDraw.Draw(image)

        for coordinates in polygon_coordinates:
            draw.line(
                coordinates,
                fill=(255, 230, 0, 255),
                width=2,
            )

        # Add a header and a footer without changing the image extent.
        panel = Image.new(
            "RGB",
            (PIXELS, PIXELS + 42),
            (25, 25, 25),
        )
        panel.paste(image.convert("RGB"), (0, 22))

        panel_draw = ImageDraw.Draw(panel)
        panel_draw.text(
            (5, 5),
            f"{granule} | {composite_name}",
            fill=(255, 255, 255),
        )

        nodata_pct = 100.0 * (
            1.0 - np.count_nonzero(valid_mask) / valid_mask.size
        )

        panel_draw.text(
            (5, PIXELS + 25),
            f"NoData: {nodata_pct:.1f}%",
            fill=(230, 230, 230),
        )

        return panel, nodata_pct

    # True colour: red=B04, green=B03, blue=B02.
    # False colour: red=B08, green=B04, blue=B03.
    composites = {
        "true_colour": ("B04", "B03", "B02"),
        "false_colour": ("B08", "B04", "B03"),
    }

    panels = {}
    print("\n=== EXPORTING EIGHT COMPARISON PANELS ===")

    for composite_name, channel_bands in composites.items():
        for granule in ITEMS:
            panel, nodata_pct = make_panel(
                granule,
                composite_name,
                channel_bands,
            )

            panels[(composite_name, granule)] = panel

            output = OUT / (
                f"nov24_repeated_99px_{granule}_{composite_name}.png"
            )
            panel.save(output)

            print(
                f"  Saved {output} "
                f"(NoData {nodata_pct:.1f}%)"
            )

    # Build one contact sheet: four granules across, two composites down.
    scale = 3
    panel_width = PIXELS * scale
    panel_height = (PIXELS + 42) * scale
    margin = 18
    heading_height = 48

    sheet_width = margin * 2 + 4 * panel_width + 3 * margin
    sheet_height = (
        heading_height + margin * 2 + 2 * panel_height + margin
    )

    sheet = Image.new(
        "RGB",
        (sheet_width, sheet_height),
        (30, 30, 30),
    )
    sheet_draw = ImageDraw.Draw(sheet)

    sheet_draw.text(
        (margin, 14),
        "24 NOV 2024 | REPEATED 99-PIXEL SCL DISAGREEMENT",
        fill="white",
    )

    for row, composite_name in enumerate(
        ("true_colour", "false_colour")
    ):
        for col, granule in enumerate(ITEMS):
            panel = panels[(composite_name, granule)]
            enlarged = panel.resize(
                (panel_width, panel_height),
                Image.Resampling.NEAREST,
            )

            x = margin + col * (panel_width + margin)
            y = heading_height + margin + row * (
                panel_height + margin
            )

            sheet.paste(enlarged, (x, y))

    contact_sheet = OUT / (
        "nov24_repeated_99px_4granule_2composite_contact_sheet.png"
    )
    sheet.save(contact_sheet)

    print("\n=== EXPORT COMPLETE ===")
    print(f"Output directory: {OUT}")
    print(f"Contact sheet: {contact_sheet}")
    print("Rows: true colour, then false colour")
    print("Columns: REK, REL, RFK, RFL")
    print("Yellow outline / cyan tint: same 99-pixel footprint")
    print("Grey diagonal hatch: NoData / outside granule coverage")
    print("No training labels or source data were changed.")

if __name__ == "__main__":
    main()
