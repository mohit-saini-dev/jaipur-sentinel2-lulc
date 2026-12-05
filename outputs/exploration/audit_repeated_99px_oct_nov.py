import csv
import json
import re
import struct
import zlib
from pathlib import Path

import numpy as np
import requests
import planetary_computer as pc
from pystac_client import Client
from pyproj import Transformer
from shapely.geometry import shape
from shapely import contains_xy


# ------------------------------------------------------------
# Configuration
# ------------------------------------------------------------

ROOT = Path("outputs/exploration")
GEOJSON = ROOT / "nov24_dark_notveg_clusters.geojson"
SOURCE_CSV = ROOT / "nov24_zone13_zone15_disagreements.csv"
OUT_CSV = ROOT / "repeated_99px_oct_nov_four_granule_scl_audit.csv"

CATALOG_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"

DATES = {
    "2024-10-25": {
        "REK": "S2B_MSIL2A_20241025T052819_R105_T43REK_20241025T173507",
        "REL": "S2B_MSIL2A_20241025T052819_R105_T43REL_20241025T173507",
        "RFK": "S2B_MSIL2A_20241025T052819_R105_T43RFK_20241025T173507",
        "RFL": "S2B_MSIL2A_20241025T052819_R105_T43RFL_20241025T173507",
    },
    "2024-11-24": {
        "REK": "S2B_MSIL2A_20241124T053049_R105_T43REK_20241124T075059",
        "REL": "S2B_MSIL2A_20241124T053049_R105_T43REL_20241124T075059",
        "RFK": "S2B_MSIL2A_20241124T053049_R105_T43RFK_20241124T075059",
        "RFL": "S2B_MSIL2A_20241124T053049_R105_T43RFL_20241124T075059",
    },
}

# Each granule's upper-left pixel-corner origin in EPSG:32643.
# Derived from the verified overlap-window mappings in the
# existing audit_oct_nov_scl_overlaps.py.
GRID_ORIGINS = {
    "REK": (499980.0, 3000000.0),
    "REL": (499980.0, 3100020.0),
    "RFK": (600000.0, 3000000.0),
    "RFL": (600000.0, 3100020.0),
}

RASTER_SIZE = 5490
TILE_SIZE = 512
TILE_COUNT = 11

SCL_LABELS = {
    0: "NoData",
    1: "Saturated/defective",
    2: "Dark area pixels",
    3: "Cloud shadows",
    4: "Vegetation",
    5: "Not vegetated",
    6: "Water",
    7: "Unclassified",
    8: "Cloud medium probability",
    9: "Cloud high probability",
    10: "Thin cirrus",
    11: "Snow/ice",
}

session = requests.Session()
catalog = Client.open(CATALOG_URL)


# ------------------------------------------------------------
# Select the exact 99 geographic pixel centres
# ------------------------------------------------------------

def load_target_points():
    with GEOJSON.open(encoding="utf-8") as f:
        features = json.load(f)["features"]

    matches = [
        feature for feature in features
        if feature["properties"].get("cluster_id") == 1
        and feature["properties"].get("overlap_pair") == "REK-REL"
    ]

    if len(matches) != 1:
        raise RuntimeError(
            f"Expected one target cluster feature, found {len(matches)}"
        )

    polygon = shape(matches[0]["geometry"])

    with SOURCE_CSV.open(encoding="utf-8") as f:
        records = list(csv.DictReader(f))

    lon = np.array([float(r["longitude"]) for r in records])
    lat = np.array([float(r["latitude"]) for r in records])

    inside = contains_xy(polygon, lon, lat)

    selected = [
        (float(x), float(y))
        for x, y, keep in zip(lon, lat, inside)
        if keep
    ]

    points = sorted(set(selected))

    if len(points) != 99:
        raise RuntimeError(
            f"Expected 99 unique target pixel centres, found {len(points)}"
        )

    print("Target polygon:", polygon.bounds)
    print("Unique geographic pixel centres:", len(points))

    return points


# ------------------------------------------------------------
# Sentinel-2 SCL COG access
# ------------------------------------------------------------

def get_scl_asset(item_id):
    search = catalog.search(
        collections=["sentinel-2-l2a"],
        ids=[item_id],
    )
    item = next(search.items(), None)

    if item is None:
        raise RuntimeError(f"STAC item not found: {item_id}")

    if "SCL" not in item.assets:
        raise RuntimeError(f"SCL asset missing: {item_id}")

    return pc.sign_url(item.assets["SCL"].href)


def read_range(url, start, length):
    end = start + length - 1

    response = session.get(
        url,
        headers={"Range": f"bytes={start}-{end}"},
        timeout=90,
    )

    if response.status_code != 206:
        raise RuntimeError(
            f"Expected HTTP 206 for bytes {start}-{end}; "
            f"received {response.status_code}"
        )

    content_range = response.headers.get("Content-Range", "")
    if not re.match(rf"bytes {start}-{end}/\d+$", content_range):
        raise RuntimeError(
            f"Unexpected Content-Range: {content_range!r}"
        )

    data = response.content

    if len(data) != length:
        raise RuntimeError(
            f"Expected {length} bytes, received {len(data)}"
        )

    return data


def read_tiff_layout(url):
    header = read_range(url, 0, 65536)

    if header[:2] != b"II":
        raise RuntimeError("Expected little-endian TIFF")

    if struct.unpack_from("<H", header, 2)[0] != 42:
        raise RuntimeError("Invalid classic TIFF header")

    ifd_offset = struct.unpack_from("<I", header, 4)[0]

    if ifd_offset + 2 > len(header):
        raise RuntimeError("TIFF IFD lies outside header range")

    count = struct.unpack_from("<H", header, ifd_offset)[0]

    if ifd_offset + 2 + count * 12 > len(header):
        raise RuntimeError("TIFF tag table lies outside header range")

    tags = {}

    for i in range(count):
        pos = ifd_offset + 2 + i * 12
        tag, typ, n, value = struct.unpack_from("<HHII", header, pos)
        tags[tag] = (typ, n, value)

    def values(tag):
        if tag not in tags:
            raise RuntimeError(f"Required TIFF tag {tag} missing")

        typ, n, value = tags[tag]

        formats = {
            1: ("B", 1),
            3: ("H", 2),
            4: ("I", 4),
        }

        if typ not in formats:
            raise RuntimeError(
                f"Unsupported TIFF field type {typ} for tag {tag}"
            )

        fmt, item_size = formats[typ]
        total_size = n * item_size

        if total_size <= 4:
            raw = struct.pack("<I", value)[:total_size]
        else:
            raw = header[value:value + total_size]

        if len(raw) != total_size:
            raise RuntimeError(f"Invalid TIFF values for tag {tag}")

        return list(struct.unpack("<" + fmt * n, raw))

    width = values(256)[0]
    height = values(257)[0]
    bits = values(258)[0]
    compression = values(259)[0]
    tile_width = values(322)[0]
    tile_height = values(323)[0]
    offsets = values(324)
    bytecounts = values(325)

    expected = (5490, 5490, 8, 8, 512, 512)

    if (
        width, height, bits, compression, tile_width, tile_height
    ) != expected:
        raise RuntimeError(
            "Unexpected SCL TIFF layout: "
            f"{width}x{height}, bits={bits}, compression={compression}, "
            f"tile={tile_width}x{tile_height}"
        )

    if len(offsets) != 121 or len(bytecounts) != 121:
        raise RuntimeError("Unexpected number of TIFF tiles")

    return offsets, bytecounts


def read_tile(url, layout, tile_row, tile_col):
    offsets, bytecounts = layout
    index = tile_row * TILE_COUNT + tile_col

    if not (0 <= index < len(offsets)):
        raise RuntimeError(f"Invalid TIFF tile index: {index}")

    compressed = read_range(
        url, offsets[index], bytecounts[index]
    )
    decoded = zlib.decompress(compressed)

    if len(decoded) != TILE_SIZE * TILE_SIZE:
        raise RuntimeError("Unexpected decoded tile size")

    return np.frombuffer(
        decoded, dtype=np.uint8
    ).reshape(TILE_SIZE, TILE_SIZE)


# ------------------------------------------------------------
# Convert the same geographic centres to each granule's pixels
# ------------------------------------------------------------

def pixel_indices(points, granule):
    x0, y_top = GRID_ORIGINS[granule]

    lon = np.array([p[0] for p in points])
    lat = np.array([p[1] for p in points])

    to_utm = Transformer.from_crs(
        "EPSG:4326", "EPSG:32643", always_xy=True
    )

    eastings, northings = to_utm.transform(lon, lat)

    # Pixel-centre coordinates:
    # x = x0 + (col + 0.5) * 20
    # y = y_top - (row + 0.5) * 20
    cols_float = (np.asarray(eastings) - x0) / 20.0 - 0.5
    rows_float = (y_top - np.asarray(northings)) / 20.0 - 0.5

    cols = np.rint(cols_float).astype(int)
    rows = np.rint(rows_float).astype(int)

    col_error = np.abs(cols_float - cols)
    row_error = np.abs(rows_float - rows)

    if np.max(col_error) > 0.02 or np.max(row_error) > 0.02:
        raise RuntimeError(
            f"{granule}: geographic centres do not align with the "
            "expected 20 m grid"
        )

    if (
        np.any(rows < 0) or np.any(rows >= RASTER_SIZE)
        or np.any(cols < 0) or np.any(cols >= RASTER_SIZE)
    ):
        raise RuntimeError(f"{granule}: sample falls outside raster")

    return rows, cols, eastings, northings


def sample_granule(url, layout, points, granule):
    rows, cols, eastings, northings = pixel_indices(
        points, granule
    )

    cache = {}
    values = []

    for row, col in zip(rows, cols):
        tile_row = int(row // TILE_SIZE)
        tile_col = int(col // TILE_SIZE)
        key = (tile_row, tile_col)

        if key not in cache:
            cache[key] = read_tile(
                url, layout, tile_row, tile_col
            )

        tile = cache[key]

        local_row = int(row % TILE_SIZE)
        local_col = int(col % TILE_SIZE)

        values.append(int(tile[local_row, local_col]))

    return (
        np.asarray(values, dtype=np.uint8),
        rows,
        cols,
        eastings,
        northings,
        len(cache),
    )


# ------------------------------------------------------------
# Main audit
# ------------------------------------------------------------

def main():
    points = load_target_points()

    all_rows = []
    date_values = {}

    for date, item_ids in DATES.items():
        print("\n" + "=" * 68)
        print("DATE:", date)
        print("=" * 68)

        date_values[date] = {}

        for granule, item_id in item_ids.items():
            print(f"\nPreparing {granule}...")

            url = get_scl_asset(item_id)
            layout = read_tiff_layout(url)

            (
                scl, rows, cols, eastings, northings, tile_count
            ) = sample_granule(
                url, layout, points, granule
            )

            date_values[date][granule] = scl

            valid = int(np.count_nonzero(scl != 0))
            unique, counts = np.unique(scl, return_counts=True)

            print("Sampled pixels:", len(scl))
            print("Valid pixels:", valid)
            print("NoData pixels:", len(scl) - valid)
            print("Distinct TIFF tiles fetched:", tile_count)
            print("SCL class counts:")

            for value, count in zip(unique, counts):
                print(
                    f"  {int(value):2d} "
                    f"{SCL_LABELS.get(int(value), 'Unknown')}: "
                    f"{int(count)}"
                )

            for i, (lon, lat) in enumerate(points):
                value = int(scl[i])

                all_rows.append({
                    "date": date,
                    "granule": granule,
                    "sample_id": i + 1,
                    "longitude": lon,
                    "latitude": lat,
                    "easting_m": float(eastings[i]),
                    "northing_m": float(northings[i]),
                    "raster_row": int(rows[i]),
                    "raster_col": int(cols[i]),
                    "scl_class": value,
                    "scl_label": SCL_LABELS.get(value, "Unknown"),
                })

        # Compare all four granules at identical locations.
        matrix = np.stack(
            [date_values[date][g] for g in ("REK", "REL", "RFK", "RFL")],
            axis=1,
        )

        print("\nFour-granule comparison:")
        print("Columns: REK, REL, RFK, RFL")

        all_valid = np.all(matrix != 0, axis=1)
        print("All-four-valid locations:", int(all_valid.sum()))

        if all_valid.any():
            valid_matrix = matrix[all_valid]
            unique_patterns, pattern_counts = np.unique(
                valid_matrix, axis=0, return_counts=True
            )

            for pattern, count in zip(unique_patterns, pattern_counts):
                print(
                    f"  {pattern.tolist()}: {int(count)} locations"
                )

            rek_diff = (
                (matrix[:, 0] != matrix[:, 1])
                & (matrix[:, 0] != 0)
                & (matrix[:, 1] != 0)
            )
            non_rek_agree = (
                (matrix[:, 1] == matrix[:, 2])
                & (matrix[:, 2] == matrix[:, 3])
                & (matrix[:, 1] != 0)
            )

            persistent_pattern = all_valid & rek_diff & non_rek_agree

            print(
                "REK differs while REL/RFK/RFL agree:",
                int(persistent_pattern.sum()),
                "locations",
            )

    # Compare each granule between the two dates.
    print("\n" + "=" * 68)
    print("OCTOBER vs NOVEMBER TEMPORAL COMPARISON")
    print("=" * 68)

    for granule in ("REK", "REL", "RFK", "RFL"):
        oct_values = date_values["2024-10-25"][granule]
        nov_values = date_values["2024-11-24"][granule]

        both_valid = (oct_values != 0) & (nov_values != 0)
        changed = both_valid & (oct_values != nov_values)

        print(f"\n{granule}:")
        print("Both-date valid:", int(both_valid.sum()))
        print("Changed class:", int(changed.sum()))

        if both_valid.any():
            print(
                "Change rate (%):",
                round(100 * changed.sum() / both_valid.sum(), 3),
            )

        if changed.any():
            transitions, counts = np.unique(
                np.stack(
                    [oct_values[changed], nov_values[changed]],
                    axis=1,
                ),
                axis=0,
                return_counts=True,
            )

            for pair, count in zip(transitions, counts):
                print(
                    f"  {int(pair[0])} -> {int(pair[1])}: "
                    f"{int(count)}"
                )

    # Write detailed sample-level results.
    fields = [
        "date", "granule", "sample_id",
        "longitude", "latitude",
        "easting_m", "northing_m",
        "raster_row", "raster_col",
        "scl_class", "scl_label",
    ]

    with OUT_CSV.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(all_rows)

    print("\n" + "=" * 68)
    print("AUDIT COMPLETE")
    print("Expected records:", 2 * 4 * 99)
    print("Written records:", len(all_rows))
    print("CSV:", OUT_CSV)
    print("No source imagery, training labels, or existing outputs modified.")


if __name__ == "__main__":
    main()
