import csv
import struct
import zlib
from pathlib import Path
from collections import defaultdict

import numpy as np
import requests
import planetary_computer as pc
from pystac_client import Client

INPUT = Path(r"outputs/exploration/nov24_zone13_zone15_disagreements.csv")
OUTPUT = Path(r"outputs/exploration/nov24_zone13_zone15_spectral_samples.csv")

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

session = requests.Session()
session.headers.update({"User-Agent": "Jaipur-Sentinel2-LULC-spectral-audit/1.0"})
tile_cache = {}
layout_cache = {}
asset_urls = {}

def parse_tiff_values(header, entry):
    tag, typ, count = struct.unpack("<HHI", entry[:8])
    value_field = entry[8:12]
    sizes = {1: 1, 3: 2, 4: 4}
    if typ not in sizes:
        raise ValueError(f"Unsupported TIFF field type {typ}, tag {tag}")
    size = sizes[typ] * count
    if size <= 4:
        raw = value_field[:size]
    else:
        offset = struct.unpack("<I", value_field)[0]
        raw = header[offset:offset + size]
    if len(raw) != size:
        raise ValueError(f"Truncated TIFF tag {tag}")
    fmt = {1: "B", 3: "H", 4: "I"}[typ]
    return list(struct.unpack("<" + fmt * count, raw))

def get_layout(granule, band):
    key = (granule, band)
    if key in layout_cache:
        return layout_cache[key]

    url = asset_urls[(granule, band)]
    response = session.get(
        url,
        headers={"Range": "bytes=0-65535", "Accept-Encoding": "identity"},
        timeout=60,
    )
    response.raise_for_status()
    header = response.content[:65536]

    if header[:2] != b"II" or struct.unpack("<H", header[2:4])[0] != 42:
        raise ValueError(f"{granule} {band}: unsupported TIFF header")

    ifd = struct.unpack("<I", header[4:8])[0]
    count = struct.unpack("<H", header[ifd:ifd+2])[0]
    tags = {}
    pos = ifd + 2

    needed = {256, 257, 258, 259, 277, 284, 317, 322, 323, 324, 325, 339}
    for _ in range(count):
        entry = header[pos:pos+12]
        tag = struct.unpack("<H", entry[:2])[0]
        if tag in needed:
            tags[tag] = parse_tiff_values(header, entry)
        pos += 12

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
        and layout["predictor"] == 1
        and layout["tile_width"] == TILE
        and layout["tile_height"] == TILE
        and layout["sample_format"] == 1
        and len(layout["offsets"]) == 484
        and len(layout["bytecounts"]) == 484
    )
    if not checks:
        raise ValueError(f"{granule} {band}: unexpected TIFF layout: {layout}")

    layout_cache[key] = layout
    return layout

def decode_tile(granule, band, tile_index):
    key = (granule, band, tile_index)
    if key in tile_cache:
        return tile_cache[key]

    layout = get_layout(granule, band)
    offset = layout["offsets"][tile_index]
    bytecount = layout["bytecounts"][tile_index]
    start, end = offset, offset + bytecount - 1

    response = session.get(
        asset_urls[(granule, band)],
        headers={"Range": f"bytes={start}-{end}", "Accept-Encoding": "identity"},
        timeout=60,
    )
    response.raise_for_status()
    payload = response.content

    if len(payload) != bytecount:
        if response.status_code == 200 and len(payload) > end:
            payload = payload[start:start + bytecount]
        if len(payload) != bytecount:
            raise RuntimeError(
                f"{granule} {band} tile {tile_index}: "
                f"expected {bytecount} bytes, received {len(payload)}"
            )

    try:
        raw = zlib.decompress(payload)
    except zlib.error:
        raw = zlib.decompress(payload, -15)

    if len(raw) != EXPECTED_BYTES:
        raise RuntimeError(
            f"{granule} {band} tile {tile_index}: "
            f"expected {EXPECTED_BYTES} decoded bytes, received {len(raw)}"
        )

    # Validated 15-bit, most-significant-bit-first sample decoding.
    bits = np.unpackbits(
        np.frombuffer(raw, dtype=np.uint8), bitorder="big"
    ).reshape(-1, 15)

    weights = 1 << np.arange(14, -1, -1, dtype=np.uint32)
    values = (bits @ weights).astype(np.uint16).reshape(TILE, TILE)

    tile_cache[key] = values
    return values

def read_pixel(granule, band, row, col):
    if not (0 <= row < RASTER and 0 <= col < RASTER):
        raise ValueError(f"Pixel outside raster: {row}, {col}")

    tile_row, local_row = divmod(row, TILE)
    tile_col, local_col = divmod(col, TILE)
    tile_index = tile_row * 22 + tile_col

    arr = decode_tile(granule, band, tile_index)
    return int(arr[local_row, local_col])

def sample_2x2(granule, band, easting, northing):
    x0, ytop = ORIGINS[granule]

    # The SCL pixel centre lies at the centre of its corresponding
    # 2x2 block of 10 m pixels. These are the upper-left indices.
    col0 = int(round((easting - 10.0 - x0) / 10.0))
    row0 = int(round((ytop - northing - 10.0) / 10.0))

    values = [
        read_pixel(granule, band, row0, col0),
        read_pixel(granule, band, row0, col0 + 1),
        read_pixel(granule, band, row0 + 1, col0),
        read_pixel(granule, band, row0 + 1, col0 + 1),
    ]
    return float(np.mean(values))

def ndvi(red, nir):
    denom = nir + red
    return (nir - red) / denom if denom else float("nan")

def main():
    if not INPUT.exists():
        raise FileNotFoundError(f"Missing input CSV: {INPUT}")

    with INPUT.open("r", newline="", encoding="utf-8-sig") as f:
        records = list(csv.DictReader(f))

    if not records:
        raise RuntimeError("The disagreement CSV contains no records.")

    print(f"Disagreement records: {len(records):,}")
    print("Opening November 24 STAC items...")

    catalog = Client.open("https://planetarycomputer.microsoft.com/api/stac/v1")
    for granule, item_id in ITEMS.items():
        item = next(
            catalog.search(collections=["sentinel-2-l2a"], ids=[item_id]).items(),
            None,
        )
        if item is None:
            raise RuntimeError(f"STAC item not found: {item_id}")
        for band in ("B04", "B08"):
            asset_urls[(granule, band)] = pc.sign_url(item.assets[band].href)

    print("Validating B04/B08 layouts...")
    for granule in ITEMS:
        for band in ("B04", "B08"):
            layout = get_layout(granule, band)
            print(
                f"  {granule} {band}: {layout['bits']}-bit, "
                f"{len(layout['offsets'])} tiles"
            )

    output_rows = []
    failures = []

    for index, rec in enumerate(records, start=1):
        pair = rec["overlap_pair"]
        granule_a, granule_b = pair.split("-")
        x = float(rec["easting_m"])
        y = float(rec["northing_m"])

        try:
            spectral = {}
            for granule in (granule_a, granule_b):
                red = sample_2x2(granule, "B04", x, y)
                nir = sample_2x2(granule, "B08", x, y)
                spectral[granule] = {
                    "red": red,
                    "nir": nir,
                    "ndvi": ndvi(red, nir),
                }

            a = spectral[granule_a]
            b = spectral[granule_b]

            output_rows.append({
                "overlap_pair": pair,
                "zone": rec["zone"],
                "longitude": rec["longitude"],
                "latitude": rec["latitude"],
                "transition": rec["transition"],
                "scl_a": rec["scl_tile_a"],
                "scl_b": rec["scl_tile_b"],
                "red_dn_a_2x2_mean": round(a["red"], 3),
                "nir_dn_a_2x2_mean": round(a["nir"], 3),
                "ndvi_a_dn_proxy": round(a["ndvi"], 6),
                "red_dn_b_2x2_mean": round(b["red"], 3),
                "nir_dn_b_2x2_mean": round(b["nir"], 3),
                "ndvi_b_dn_proxy": round(b["ndvi"], 6),
                "ndvi_difference_a_minus_b": round(a["ndvi"] - b["ndvi"], 6),
                "absolute_ndvi_difference": round(abs(a["ndvi"] - b["ndvi"]), 6),
            })

        except Exception as exc:
            failures.append((index, pair, str(exc)))

        if index % 100 == 0 or index == len(records):
            print(
                f"Processed {index:,}/{len(records):,}; "
                f"spectral rows {len(output_rows):,}; failures {len(failures):,}; "
                f"decoded tiles cached {len(tile_cache):,}"
            )

    fields = [
        "overlap_pair", "zone", "longitude", "latitude", "transition",
        "scl_a", "scl_b",
        "red_dn_a_2x2_mean", "nir_dn_a_2x2_mean", "ndvi_a_dn_proxy",
        "red_dn_b_2x2_mean", "nir_dn_b_2x2_mean", "ndvi_b_dn_proxy",
        "ndvi_difference_a_minus_b", "absolute_ndvi_difference",
    ]

    with OUTPUT.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(output_rows)

    print("\n=== SPECTRAL COMPARISON SUMMARY ===")
    grouped = defaultdict(list)
    for row in output_rows:
        grouped[(row["overlap_pair"], row["zone"])].append(row)

    for (pair, zone), group in sorted(grouped.items()):
        delta = np.array(
            [r["absolute_ndvi_difference"] for r in group], dtype=float
        )
        a_ndvi = np.array([r["ndvi_a_dn_proxy"] for r in group], dtype=float)
        b_ndvi = np.array([r["ndvi_b_dn_proxy"] for r in group], dtype=float)

        print(
            f"{pair:9s} | {zone:8s} | n={len(group):4d} | "
            f"median NDVI A/B={np.median(a_ndvi):.4f}/{np.median(b_ndvi):.4f} | "
            f"median abs delta={np.median(delta):.5f} | "
            f"P90 abs delta={np.percentile(delta, 90):.5f}"
        )

    print("\n=== COMPLETION ===")
    print(f"Successful spectral samples: {len(output_rows):,}")
    print(f"Failed samples: {len(failures):,}")
    print(f"Output: {OUTPUT}")

    if failures:
        print("\nFirst 15 failures:")
        for failure in failures[:15]:
            print(failure)

    print(
        "\nInterpretation note: NDVI here is calculated from mean raw DN "
        "values in each 2x2 block. It is a comparative DN-based proxy, "
        "not yet an offset-corrected surface-reflectance product."
    )

if __name__ == "__main__":
    main()
