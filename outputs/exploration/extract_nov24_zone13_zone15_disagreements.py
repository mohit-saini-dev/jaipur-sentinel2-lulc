import csv
import re
import struct
import zlib
from collections import Counter

import numpy as np
import requests
import planetary_computer as pc
from pystac_client import Client
from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform as shapely_transform
from shapely import contains_xy
import json

ROOT = "."
OUT = r"outputs/exploration/nov24_zone13_zone15_disagreements.csv"

ITEMS = {
    "REK": "S2B_MSIL2A_20241124T053049_R105_T43REK_20241124T075059",
    "REL": "S2B_MSIL2A_20241124T053049_R105_T43REL_20241124T075059",
    "RFK": "S2B_MSIL2A_20241124T053049_R105_T43RFK_20241124T075059",
    "RFL": "S2B_MSIL2A_20241124T053049_R105_T43RFL_20241124T075059",
}

TILE_SIZE = 512
TILE_COUNT = 11
RASTER_SIZE = 5490

def parse_values(header, entry):
    tag, typ, count = struct.unpack("<HHI", entry[:8])
    value_field = entry[8:12]
    type_sizes = {1: 1, 3: 2, 4: 4}
    if typ not in type_sizes:
        raise ValueError(f"Unsupported TIFF field type {typ} for tag {tag}")
    size = type_sizes[typ] * count
    raw = value_field[:size] if size <= 4 else header[struct.unpack("<I", value_field)[0]:
                                                struct.unpack("<I", value_field)[0] + size]
    fmt = {1: "B", 3: "H", 4: "I"}[typ]
    return list(struct.unpack("<" + fmt * count, raw))

def read_tiff_layout(url, session):
    response = session.get(url, headers={"Range": "bytes=0-65535",
                                         "Accept-Encoding": "identity"}, timeout=60)
    response.raise_for_status()
    header = response.content[:65536]

    if header[:2] != b"II" or struct.unpack("<H", header[2:4])[0] != 42:
        raise ValueError("Expected a little-endian classic TIFF")

    ifd_offset = struct.unpack("<I", header[4:8])[0]
    entry_count = struct.unpack("<H", header[ifd_offset:ifd_offset + 2])[0]
    tags = {}
    pos = ifd_offset + 2

    for _ in range(entry_count):
        entry = header[pos:pos + 12]
        tag = struct.unpack("<H", entry[:2])[0]
        if tag in {256, 257, 258, 259, 277, 322, 323, 324, 325}:
            tags[tag] = parse_values(header, entry)
        pos += 12

    required = [256, 257, 258, 259, 277, 322, 323, 324, 325]
    missing = [tag for tag in required if tag not in tags]
    if missing:
        raise ValueError(f"Missing TIFF tags: {missing}")

    layout = {
        "width": tags[256][0],
        "height": tags[257][0],
        "bits": tags[258][0],
        "compression": tags[259][0],
        "samples": tags[277][0],
        "tile_width": tags[322][0],
        "tile_height": tags[323][0],
        "offsets": tags[324],
        "bytecounts": tags[325],
    }

    if (layout["width"], layout["height"]) != (5490, 5490):
        raise ValueError(f"Unexpected raster dimensions: {layout['width']} x {layout['height']}")
    if layout["bits"] != 8 or layout["compression"] != 8:
        raise ValueError(f"Unexpected SCL encoding: bits={layout['bits']}, compression={layout['compression']}")
    if len(layout["offsets"]) != 121 or len(layout["bytecounts"]) != 121:
        raise ValueError("Unexpected number of TIFF tiles")

    return layout

def load_scl_tile(item_id, session):
    catalog = Client.open("https://planetarycomputer.microsoft.com/api/stac/v1")
    search = catalog.search(collections=["sentinel-2-l2a"], ids=[item_id])
    item = next(search.items(), None)
    if item is None:
        raise RuntimeError(f"STAC item not found: {item_id}")

    url = pc.sign_url(item.assets["SCL"].href)
    layout = read_tiff_layout(url, session)
    raster = np.zeros((RASTER_SIZE, RASTER_SIZE), dtype=np.uint8)

    print(f"\nLoading {item_id.split('_T')[-1][:5]} SCL tiles...")
    for tile_index, (offset, bytecount) in enumerate(
        zip(layout["offsets"], layout["bytecounts"])
    ):
        row, col = divmod(tile_index, TILE_COUNT)
        start = offset
        end = offset + bytecount - 1
        response = session.get(
            url,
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
                    f"Tile {tile_index}: expected {bytecount} bytes, got {len(payload)}"
                )

        decoded = zlib.decompress(payload)
        tile = np.frombuffer(decoded, dtype=np.uint8).reshape(TILE_SIZE, TILE_SIZE)

        r0, c0 = row * TILE_SIZE, col * TILE_SIZE
        r1, c1 = min(r0 + TILE_SIZE, RASTER_SIZE), min(c0 + TILE_SIZE, RASTER_SIZE)
        raster[r0:r1, c0:c1] = tile[:r1-r0, :c1-c0]

        if (tile_index + 1) % 30 == 0 or tile_index == 120:
            print(f"  {tile_index + 1}/121 tiles")

    return raster

def zone_number(properties):
    for key in ("ZONE_NUMBER", "ZONE_NAME"):
        value = str(properties.get(key, ""))
        match = re.search(r"\b(\d+)\b", value)
        if match:
            return int(match.group(1))
    return None

def main():
    session = requests.Session()
    session.headers.update({"User-Agent": "Jaipur-Sentinel2-LULC-audit/1.0"})

    print("=== LOADING NOVEMBER 24 SCL DATA ===")
    rasters = {}
    for name, item_id in ITEMS.items():
        rasters[name] = load_scl_tile(item_id, session)

    with open(r"data/study_area/jaipur_administrative_zones.geojson",
              "r", encoding="utf-8-sig") as f:
        geojson = json.load(f)

    to_utm = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True)
    to_wgs = Transformer.from_crs("EPSG:32643", "EPSG:4326", always_xy=True)

    zones = {}
    for feature in geojson["features"]:
        number = zone_number(feature.get("properties", {}))
        if number in (13, 15):
            geom = shape(feature["geometry"])
            zones[number] = shapely_transform(to_utm.transform, geom)

    if set(zones) != {13, 15}:
        raise RuntimeError(f"Could not identify both Zone 13 and Zone 15. Found: {list(zones)}")

    # Each tuple: pair name, tile A, tile B, A row/col start,
    # B row/col start, overlap top-left easting/northing.
    overlaps = [
        ("REK-REL", "REK", "REL", 0, 0, 5001, 0, 499980, 3000000),
        ("REK-RFK", "REK", "RFK", 0, 5001, 0, 0, 600000, 3000000),
        ("REL-RFL", "REL", "RFL", 0, 5001, 0, 0, 600000, 3100020),
        ("RFK-RFL", "RFK", "RFL", 0, 0, 5001, 0, 600000, 3000000),
        ("REK-RFL", "REK", "RFL", 0, 5001, 5001, 0, 600000, 3000000),
        ("REL-RFK", "REL", "RFK", 5001, 5001, 0, 0, 600000, 3000000),
    ]

    records = []
    print("\n=== NOVEMBER DISAGREEMENT EXTRACTION ===")

    for pair, a_name, b_name, ar, ac, br, bc, x0, ytop in overlaps:
        a = rasters[a_name][ar:ar+489, ac:ac+489 if pair in ("REK-RFL", "REL-RFK") else 5490]
        b = rasters[b_name][br:br+489, bc:bc+489 if pair in ("REK-RFL", "REL-RFK") else 5490]

        # For horizontal overlaps, the 489-pixel dimension is columns.
        if pair in ("REK-RFK", "REL-RFL"):
            a = rasters[a_name][:, 5001:5490]
            b = rasters[b_name][:, 0:489]
        elif pair in ("REK-REL", "RFK-RFL"):
            a = rasters[a_name][0:489, :]
            b = rasters[b_name][5001:5490, :]
        elif pair == "REK-RFL":
            a = rasters["REK"][0:489, 5001:5490]
            b = rasters["RFL"][5001:5490, 0:489]
        elif pair == "REL-RFK":
            a = rasters["REL"][5001:5490, 5001:5490]
            b = rasters["RFK"][0:489, 0:489]

        if a.shape != b.shape:
            raise RuntimeError(f"{pair}: overlap shape mismatch {a.shape} vs {b.shape}")

        valid = (a > 0) & (b > 0)
        diff = valid & (a != b)
        total_valid = int(valid.sum())
        total_diff = int(diff.sum())
        print(f"\n{pair}: {total_diff:,} disagreements / {total_valid:,} both-valid "
              f"({100*total_diff/max(total_valid,1):.6f}%)")

        # Process in row chunks to limit temporary coordinate-array memory.
        for zone_id, polygon in zones.items():
            zone_valid = 0
            zone_diff = 0
            transitions = Counter()

            for r_start in range(0, a.shape[0], 128):
                r_end = min(r_start + 128, a.shape[0])
                rows = np.arange(r_start, r_end, dtype=np.float64)[:, None]
                cols = np.arange(a.shape[1], dtype=np.float64)[None, :]
                xx = x0 + (cols + 0.5) * 20.0
                yy = ytop - (rows + 0.5) * 20.0
                inside = contains_xy(polygon, xx, yy)

                chunk_valid = valid[r_start:r_end] & inside
                chunk_diff = diff[r_start:r_end] & inside
                zone_valid += int(chunk_valid.sum())
                zone_diff += int(chunk_diff.sum())

                rr, cc = np.nonzero(chunk_diff)
                if len(rr):
                    for local_r, local_c in zip(rr, cc):
                        global_r = r_start + int(local_r)
                        global_c = int(local_c)
                        va = int(a[global_r, global_c])
                        vb = int(b[global_r, global_c])
                        transitions[(va, vb)] += 1

                        easting = x0 + (global_c + 0.5) * 20.0
                        northing = ytop - (global_r + 0.5) * 20.0
                        lon, lat = to_wgs.transform(easting, northing)

                        r0, r1 = max(0, global_r-1), min(a.shape[0], global_r+2)
                        c0, c1 = max(0, global_c-1), min(a.shape[1], global_c+2)
                        local_diff_count = int(diff[r0:r1, c0:c1].sum())

                        records.append({
                            "overlap_pair": pair,
                            "zone": f"Zone {zone_id}",
                            "overlap_row": global_r,
                            "overlap_col": global_c,
                            "easting_m": round(easting, 2),
                            "northing_m": round(northing, 2),
                            "longitude": round(lon, 7),
                            "latitude": round(lat, 7),
                            "scl_tile_a": va,
                            "scl_tile_b": vb,
                            "transition": f"{va}->{vb}",
                            "disagreements_in_3x3_neighbourhood": local_diff_count,
                        })

            if zone_valid:
                print(f"  Zone {zone_id}: {zone_diff:,}/{zone_valid:,} "
                      f"({100*zone_diff/zone_valid:.6f}%)")
                print(f"    Transitions: {dict(transitions.most_common())}")

    with open(OUT, "w", newline="", encoding="utf-8") as f:
        fields = [
            "overlap_pair", "zone", "overlap_row", "overlap_col",
            "easting_m", "northing_m", "longitude", "latitude",
            "scl_tile_a", "scl_tile_b", "transition",
            "disagreements_in_3x3_neighbourhood",
        ]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records)

    print("\n=== COMPLETE ===")
    print(f"Disagreement records saved: {len(records):,}")
    print(f"CSV: {OUT}")
    print("No original imagery, training data, or project outputs were modified.")

if __name__ == "__main__":
    main()
