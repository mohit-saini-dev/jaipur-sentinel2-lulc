import requests
import struct
import zlib
import json
import numpy as np
from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform as transform_geometry
from shapely import contains_xy
import planetary_computer as pc
from pystac_client import Client

CATALOG_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"

DATES = {
    "OCTOBER 25, 2024": {
        "REK": "S2B_MSIL2A_20241025T052819_R105_T43REK_20241025T173507",
        "REL": "S2B_MSIL2A_20241025T052819_R105_T43REL_20241025T173507",
        "RFK": "S2B_MSIL2A_20241025T052819_R105_T43RFK_20241025T173507",
        "RFL": "S2B_MSIL2A_20241025T052819_R105_T43RFL_20241025T173507",
    },
    "NOVEMBER 24, 2024": {
        "REK": "S2B_MSIL2A_20241124T053049_R105_T43REK_20241124T075059",
        "REL": "S2B_MSIL2A_20241124T053049_R105_T43REL_20241124T075059",
        "RFK": "S2B_MSIL2A_20241124T053049_R105_T43RFK_20241124T075059",
        "RFL": "S2B_MSIL2A_20241124T053049_R105_T43RFL_20241124T075059",
    },
}

session = requests.Session()

catalog = Client.open(CATALOG_URL)

# Load the 23-zone study area and transform it to the Sentinel-2 grid CRS.
geojson_path = "data/study_area/jaipur_administrative_zones.geojson"
with open(geojson_path, "r", encoding="utf-8-sig") as f:
    zone_data = json.load(f)

transformer = Transformer.from_crs(
    "EPSG:4326", "EPSG:32643", always_xy=True
)

ZONES = []
for feature in zone_data["features"]:
    geom = shape(feature["geometry"])
    geom = transform_geometry(transformer.transform, geom)
    props = feature.get("properties", {})
    zone_name = (
        props.get("ZONE_NUMBER")
        or props.get("ZONE_NAME")
        or "Unknown zone"
    )
    ZONES.append((str(zone_name), geom))


def study_area_audit(a, b, x0, y_top):
    rows, cols = np.indices(a.shape)
    xs = x0 + (cols + 0.5) * 20
    ys = y_top - (rows + 0.5) * 20

    different = a != b
    both_valid = (a != 0) & (b != 0)
    total_study = 0
    total_different = 0
    total_valid = 0
    total_valid_different = 0

    print("Study-area intersection:")
    for zone_name, geom in ZONES:
        mask = contains_xy(geom, xs, ys)
        count = int(mask.sum())
        if count == 0:
            continue

        diff_count = int((different & mask).sum())
        valid_count = int((both_valid & mask).sum())
        valid_diff = int((different & both_valid & mask).sum())

        total_study += count
        total_different += diff_count
        total_valid += valid_count
        total_valid_different += valid_diff

        rate = 100 * valid_diff / valid_count if valid_count else 0
        print(
            f"  {zone_name}: {valid_diff}/{valid_count} "
            f"both-valid disagreements ({rate:.6f}%)"
        )

    print(
        f"  ALL ZONES: {total_valid_different}/{total_valid} "
        f"both-valid disagreements "
        f"({100 * total_valid_different / total_valid:.6f}%)"
        if total_valid else "  ALL ZONES: no valid intersecting pixels"
    )
    print("  Total study-area pixels:", total_study)


def get_scl_asset(item_id):
    search = catalog.search(
        collections=["sentinel-2-l2a"],
        ids=[item_id]
    )
    item = next(search.items(), None)

    if item is None:
        raise RuntimeError(f"STAC item not found: {item_id}")

    return pc.sign_url(item.assets["SCL"].href)


def read_range(url, start, length):
    response = session.get(
        url,
        headers={"Range": f"bytes={start}-{start + length - 1}"},
        timeout=90
    )
    response.raise_for_status()

    data = response.content
    if len(data) != length:
        raise RuntimeError(
            f"Unexpected range length: expected {length}, got {len(data)}"
        )
    return data


def read_tiff_layout(url):
    header = read_range(url, 0, 65536)

    if header[:2] != b"II":
        raise RuntimeError("Expected little-endian TIFF")

    if struct.unpack_from("<H", header, 2)[0] != 42:
        raise RuntimeError("Invalid classic TIFF header")

    ifd_offset = struct.unpack_from("<I", header, 4)[0]
    count = struct.unpack_from("<H", header, ifd_offset)[0]

    tags = {}
    for i in range(count):
        pos = ifd_offset + 2 + i * 12
        tag, typ, n, value = struct.unpack_from("<HHII", header, pos)
        tags[tag] = (typ, n, value)

    def values(tag):
        typ, n, value = tags[tag]

        # TIFF field types: BYTE=1, SHORT=3, LONG=4.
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

        # TIFF values occupying at most four bytes are stored inline.
        if total_size <= 4:
            raw = struct.pack("<I", value)[:total_size]
        else:
            raw = header[value:value + total_size]

        if len(raw) != total_size:
            raise RuntimeError(f"Tag {tag} values exceed header range")

        return list(struct.unpack("<" + fmt * n, raw))

    width = values(256)[0]
    height = values(257)[0]
    bits = values(258)[0]
    compression = values(259)[0]
    tile_width = values(322)[0]
    tile_height = values(323)[0]
    offsets = values(324)
    bytecounts = values(325)

    if (width, height, bits, compression, tile_width, tile_height) != (
        5490, 5490, 8, 8, 512, 512
    ):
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
    index = tile_row * 11 + tile_col

    compressed = read_range(
        url, offsets[index], bytecounts[index]
    )
    decoded = zlib.decompress(compressed)

    if len(decoded) != 512 * 512:
        raise RuntimeError("Unexpected decoded tile size")

    return np.frombuffer(decoded, dtype=np.uint8).reshape(512, 512)


def read_window(url, layout, r0, r1, c0, c1):
    result = np.empty((r1 - r0, c1 - c0), dtype=np.uint8)

    for tr in range(r0 // 512, (r1 - 1) // 512 + 1):
        for tc in range(c0 // 512, (c1 - 1) // 512 + 1):
            tile = read_tile(url, layout, tr, tc)

            gr0, gr1 = tr * 512, tr * 512 + 512
            gc0, gc1 = tc * 512, tc * 512 + 512

            ir0, ir1 = max(r0, gr0), min(r1, gr1)
            ic0, ic1 = max(c0, gc0), min(c1, gc1)

            result[
                ir0-r0:ir1-r0,
                ic0-c0:ic1-c0
            ] = tile[
                ir0-gr0:ir1-gr0,
                ic0-gc0:ic1-gc0
            ]

    return result


def audit_pair(name, a, b, x0, y_top):
    if a.shape != b.shape:
        raise RuntimeError(f"Shape mismatch in {name}")

    different = a != b
    both_valid = (a != 0) & (b != 0)
    both_valid_diff = different & both_valid

    # Exclude a one-pixel boundary from the interior check.
    interior = np.zeros(a.shape, dtype=bool)
    if min(a.shape) > 2:
        interior[1:-1, 1:-1] = True

    interior_diff = different & interior

    total = a.size
    valid_count = int(both_valid.sum())
    diff_count = int(different.sum())
    valid_diff_count = int(both_valid_diff.sum())

    print(f"\n--- {name} ---")
    print("Shape:", a.shape)
    print("Total pixels:", total)
    print("Different:", diff_count)
    print("Overall disagreement (%):", round(100 * diff_count / total, 6))
    print("Both-valid:", valid_count)
    print("Both-valid disagreements:", valid_diff_count)

    if valid_count:
        print(
            "Both-valid disagreement (%):",
            round(100 * valid_diff_count / valid_count, 6)
        )

    print("NoData in both:", int(((a == 0) & (b == 0)).sum()))
    print(
        "NoData in only one:",
        int(((a == 0) ^ (b == 0)).sum())
    )
    print("Interior disagreements:", int(interior_diff.sum()))

    if valid_diff_count:
        pairs, counts = np.unique(
            np.stack([a[both_valid_diff], b[both_valid_diff]], axis=1),
            axis=0,
            return_counts=True
        )
        print("Disagreement transitions:")
        for pair, count in zip(pairs, counts):
            print(f"  {int(pair[0])} -> {int(pair[1])}: {int(count)}")


# Each tuple describes matching windows in the two overlapping granules.
OVERLAPS = [
    ("REK-REL", "REK", (0, 489, 0, 5490),
     "REL", (5001, 5490, 0, 5490), 499980, 3000000),

    ("REK-RFK", "REK", (0, 5490, 5001, 5490),
     "RFK", (0, 5490, 0, 489), 600000, 3000000),

    ("REL-RFL", "REL", (0, 5490, 5001, 5490),
     "RFL", (0, 5490, 0, 489), 600000, 3100020),

    ("RFK-RFL", "RFK", (0, 489, 0, 5490),
     "RFL", (5001, 5490, 0, 5490), 600000, 3000000),

    ("REK-RFL", "REK", (0, 489, 5001, 5490),
     "RFL", (5001, 5490, 0, 489), 600000, 3000000),

    ("REL-RFK", "REL", (5001, 5490, 5001, 5490),
     "RFK", (0, 489, 0, 489), 600000, 3000000),
]


for date_label, item_ids in DATES.items():
    print("\n" + "=" * 65)
    print(date_label)
    print("=" * 65)

    urls = {}
    layouts = {}

    for tile, item_id in item_ids.items():
        print(f"\nPreparing {tile}...")
        urls[tile] = get_scl_asset(item_id)
        layouts[tile] = read_tiff_layout(urls[tile])
        print(f"{tile}: TIFF layout validated")

    for (
        overlap_name, tile_a, window_a, tile_b, window_b, x0, y_top
    ) in OVERLAPS:
        print(f"\nReading {overlap_name} overlap...")

        a = read_window(urls[tile_a], layouts[tile_a], *window_a)
        b = read_window(urls[tile_b], layouts[tile_b], *window_b)

        audit_pair(
            f"{date_label} {overlap_name}",
            a,
            b,
            x0,
            y_top
        )
        study_area_audit(a, b, x0, y_top)

print("\nAll October and November overlap audits completed.")
print("No source imagery, GeoJSON, or training data modified.")
