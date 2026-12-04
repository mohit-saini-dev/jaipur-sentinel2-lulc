import csv
import struct
import zlib
from pathlib import Path

import numpy as np
import pandas as pd
import requests
import planetary_computer as pc
from pystac_client import Client
from PIL import Image, ImageDraw, ImageFont

# ------------------------------------------------------------
# Configuration
# ------------------------------------------------------------

INPUT_CSV = Path(
    "outputs/exploration/repeated_99px_oct_nov_four_granule_scl_audit.csv"
)
OUT_DIR = Path(
    "outputs/exploration/repeated_99px_scl_neighbourhood_audit"
)
OUT_DIR.mkdir(parents=True, exist_ok=True)

DATE = "2024-11-24"
GRANULES = {
    "REK": "S2B_MSIL2A_20241124T053049_R105_T43REK_20241124T075059",
    "REL": "S2B_MSIL2A_20241124T053049_R105_T43REL_20241124T075059",
    "RFK": "S2B_MSIL2A_20241124T053049_R105_T43RFK_20241124T075059",
    "RFL": "S2B_MSIL2A_20241124T053049_R105_T43RFL_20241124T075059",
}

# EPSG:32643 SCL grid origins, verified from the existing overlap audit.
ORIGINS = {
    "REK": (499980.0, 3000000.0),
    "REL": (499980.0, 3100020.0),
    "RFK": (600000.0, 3000000.0),
    "RFL": (600000.0, 3100020.0),
}

PIXEL_SIZE = 20
PAD = 2

LABELS = {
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

# Distinct display colours; NoData is rendered separately.
PALETTE = {
    0: (205, 205, 205),
    1: (255, 0, 0),
    2: (65, 65, 65),
    3: (130, 75, 35),
    4: (0, 150, 55),
    5: (255, 220, 75),
    6: (35, 100, 230),
    7: (140, 140, 140),
    8: (135, 205, 235),
    9: (45, 65, 180),
    10: (220, 80, 220),
    11: (245, 245, 245),
}

EXPECTED_CLASSES = {
    "REK": 2,
    "REL": 5,
    "RFK": 5,
    "RFL": 5,
}

# ------------------------------------------------------------
# Read and validate the existing sample-centre CSV
# ------------------------------------------------------------

df = pd.read_csv(INPUT_CSV)
df = df[df["date"] == DATE].copy()

if set(df["granule"].unique()) != set(GRANULES):
    raise RuntimeError("Unexpected granule list in input CSV")

samples = {}

for granule in GRANULES:
    g = df[df["granule"] == granule].copy()

    if len(g) != 99:
        raise RuntimeError(f"{granule}: expected 99 records, got {len(g)}")

    if g["sample_id"].nunique() != 99:
        raise RuntimeError(f"{granule}: sample IDs are not unique")

    if g[["raster_row", "raster_col"]].duplicated().any():
        raise RuntimeError(f"{granule}: duplicate SCL cell mappings")

    classes = set(g["scl_class"].astype(int))
    if classes != {EXPECTED_CLASSES[granule]}:
        raise RuntimeError(
            f"{granule}: unexpected target classes {classes}"
        )

    samples[granule] = g.sort_values("sample_id").reset_index(drop=True)

# Check that the four CSV groups describe the same physical sample centres.
reference = samples["REK"].set_index("sample_id")

for granule in ("REL", "RFK", "RFL"):
    other = samples[granule].set_index("sample_id")

    for col in ("easting_m", "northing_m"):
        delta = (
            reference[col].sort_index()
            - other[col].sort_index()
        ).abs().max()

        if delta > 0.5:
            raise RuntimeError(
                f"{granule}: sample-centre coordinates differ by "
                f"{delta:.3f} m in {col}"
            )

# ------------------------------------------------------------
# Sentinel-2 SCL tiled TIFF reader
# ------------------------------------------------------------

session = requests.Session()
catalog = Client.open(
    "https://planetarycomputer.microsoft.com/api/stac/v1"
)


def get_scl_asset(item_id):
    search = catalog.search(
        collections=["sentinel-2-l2a"],
        ids=[item_id],
    )
    item = next(search.items(), None)

    if item is None:
        raise RuntimeError(f"STAC item not found: {item_id}")

    return pc.sign_url(item.assets["SCL"].href)


def read_range(url, start, length):
    response = session.get(
        url,
        headers={"Range": f"bytes={start}-{start + length - 1}"},
        timeout=90,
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
        formats = {
            1: ("B", 1),
            3: ("H", 2),
            4: ("I", 4),
        }

        if typ not in formats:
            raise RuntimeError(f"Unsupported TIFF field type {typ}")

        fmt, item_size = formats[typ]
        total_size = n * item_size

        if total_size <= 4:
            raw = struct.pack("<I", value)[:total_size]
        else:
            raw = header[value:value + total_size]

        if len(raw) != total_size:
            raise RuntimeError(f"TIFF tag {tag} exceeds header range")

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
    actual = (
        width, height, bits, compression, tile_width, tile_height
    )

    if actual != expected:
        raise RuntimeError(f"Unexpected TIFF layout: {actual}")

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

    return np.frombuffer(
        decoded, dtype=np.uint8
    ).reshape(512, 512)


def read_window(url, layout, r0, r1, c0, c1):
    result = np.empty(
        (r1 - r0, c1 - c0), dtype=np.uint8
    )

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


def read_padded_window(url, layout, r0, r1, c0, c1):
    """Read a window and fill areas outside the granule with NoData (0)."""
    result = np.zeros(
        (r1 - r0, c1 - c0), dtype=np.uint8
    )

    cr0 = max(0, r0)
    cr1 = min(5490, r1)
    cc0 = max(0, c0)
    cc1 = min(5490, c1)

    if cr0 < cr1 and cc0 < cc1:
        clipped = read_window(
            url, layout, cr0, cr1, cc0, cc1
        )

        result[
            cr0-r0:cr1-r0,
            cc0-c0:cc1-c0
        ] = clipped

    return result


# ------------------------------------------------------------
# Build common local masks and read each granule
# ------------------------------------------------------------

rasters = {}
target_masks = {}
three_masks = {}
five_masks = {}
window_info = {}

for granule, item_id in GRANULES.items():
    g = samples[granule]

    rows = g["raster_row"].astype(int).to_numpy()
    cols = g["raster_col"].astype(int).to_numpy()

    r0 = int(rows.min()) - PAD
    r1 = int(rows.max()) + PAD + 1
    c0 = int(cols.min()) - PAD
    c1 = int(cols.max()) + PAD + 1

    height = r1 - r0
    width = c1 - c0

    target = np.zeros((height, width), dtype=bool)
    three = np.zeros_like(target)
    five = np.zeros_like(target)

    for row, col in zip(rows, cols):
        rr = row - r0
        cc = col - c0

        target[rr, cc] = True
        three[
            max(0, rr-1):min(height, rr+2),
            max(0, cc-1):min(width, cc+2)
        ] = True
        five[
            max(0, rr-2):min(height, rr+3),
            max(0, cc-2):min(width, cc+3)
        ] = True

    # Confirm identical target geometry in the common local window.
    if target_masks:
        first = next(iter(target_masks.values()))
        if target.shape != first.shape or not np.array_equal(target, first):
            raise RuntimeError(
                f"{granule}: target sample-cell geometry differs "
                "from the other granules"
            )

    print(f"\nFetching {granule} SCL neighbourhood...")
    url = get_scl_asset(item_id)
    layout = read_tiff_layout(url)
    raster = read_padded_window(url, layout, r0, r1, c0, c1)

    if raster.shape != target.shape:
        raise RuntimeError(f"{granule}: unexpected raster window shape")

    if not np.all(raster[target] == EXPECTED_CLASSES[granule]):
        raise RuntimeError(
            f"{granule}: fetched SCL values do not match target CSV"
        )

    rasters[granule] = raster
    target_masks[granule] = target
    three_masks[granule] = three
    five_masks[granule] = five
    window_info[granule] = (r0, r1, c0, c1)

    print(
        f"  Window: {raster.shape[0]} rows × {raster.shape[1]} columns"
    )
    print(
        f"  Target cells: {int(target.sum())}; "
        f"3x3 union: {int(three.sum())}; "
        f"5x5 union: {int(five.sum())}"
    )
    print(
        f"  NoData in full window: {int((raster == 0).sum())}"
    )

# ------------------------------------------------------------
# Class-count CSV
# ------------------------------------------------------------

regions = {
    "target_99_cells": lambda t, three, five: t,
    "neighbourhood_3x3_union": lambda t, three, five: three,
    "neighbourhood_5x5_union": lambda t, three, five: five,
    "surrounding_5x5_excluding_target": lambda t, three, five: five & ~t,
}

csv_rows = []

for granule in GRANULES:
    raster = rasters[granule]
    target = target_masks[granule]
    three = three_masks[granule]
    five = five_masks[granule]

    for region_name, mask_fn in regions.items():
        mask = mask_fn(target, three, five)
        values = raster[mask]

        total_cells = int(mask.sum())
        valid_cells = int((values != 0).sum())

        for class_id in range(12):
            count = int((values == class_id).sum())

            if count == 0:
                continue

            csv_rows.append({
                "date": DATE,
                "granule": granule,
                "region": region_name,
                "scl_class": class_id,
                "scl_label": LABELS[class_id],
                "class_count": count,
                "total_cells_in_region": total_cells,
                "valid_cells_in_region": valid_cells,
                "percent_of_all_region_cells": (
                    100 * count / total_cells if total_cells else 0
                ),
                "percent_of_valid_region_cells": (
                    100 * count / valid_cells
                    if valid_cells and class_id != 0
                    else None
                ),
            })

summary_path = OUT_DIR / "nov24_scl_neighbourhood_class_counts.csv"

pd.DataFrame(csv_rows).to_csv(
    summary_path, index=False, float_format="%.3f"
)

# ------------------------------------------------------------
# Spatial comparison image: four panels, common local extent
# ------------------------------------------------------------

CELL = 38
LEFT = 65
TOP = 65
PANEL_GAP_X = 75
PANEL_GAP_Y = 105
PANEL_W = LEFT + rasters["REK"].shape[1] * CELL + 25
PANEL_H = TOP + rasters["REK"].shape[0] * CELL + 55

canvas = Image.new(
    "RGB",
    (PANEL_W * 2 + PANEL_GAP_X + 30,
     PANEL_H * 2 + PANEL_GAP_Y + 100),
    (250, 250, 250),
)
draw = ImageDraw.Draw(canvas)

try:
    font = ImageFont.truetype(
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 16
    )
    small_font = ImageFont.truetype(
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 12
    )
    title_font = ImageFont.truetype(
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 21
    )
except OSError:
    font = ImageFont.load_default()
    small_font = ImageFont.load_default()
    title_font = ImageFont.load_default()

draw.text(
    (30, 18),
    "24 Nov 2024 — SCL neighbourhood comparison (20 m grid)",
    fill=(20, 20, 20),
    font=title_font,
)

positions = {
    "REK": (20, 65),
    "REL": (20 + PANEL_W + PANEL_GAP_X, 65),
    "RFK": (20, 65 + PANEL_H + PANEL_GAP_Y),
    "RFL": (20 + PANEL_W + PANEL_GAP_X,
            65 + PANEL_H + PANEL_GAP_Y),
}

for granule, (px, py) in positions.items():
    raster = rasters[granule]
    target = target_masks[granule]
    rows, cols = raster.shape

    draw.text(
        (px + LEFT, py + 8),
        f"{granule} — target SCL class {EXPECTED_CLASSES[granule]}",
        fill=(15, 15, 15),
        font=font,
    )

    gx = px + LEFT
    gy = py + TOP

    # Draw SCL cells and light grid lines.
    for r in range(rows):
        for c in range(cols):
            value = int(raster[r, c])
            colour = PALETTE.get(value, (180, 180, 180))

            x0 = gx + c * CELL
            y0 = gy + r * CELL
            x1 = x0 + CELL
            y1 = y0 + CELL

            draw.rectangle(
                (x0, y0, x1, y1),
                fill=colour,
                outline=(225, 225, 225),
                width=1,
            )

            # Diagonal marks distinguish NoData from ordinary classes.
            if value == 0:
                draw.line(
                    (x0 + 5, y1 - 5, x1 - 5, y0 + 5),
                    fill=(145, 145, 145),
                    width=2,
                )

    # Outline only the external boundary of the target-cell union.
    edge_colour = (255, 30, 160)
    edge_width = 5

    for r, c in zip(*np.where(target)):
        x0 = gx + c * CELL
        y0 = gy + r * CELL
        x1 = x0 + CELL
        y1 = y0 + CELL

        if r == 0 or not target[r-1, c]:
            draw.line((x0, y0, x1, y0), fill=edge_colour, width=edge_width)
        if r == rows-1 or not target[r+1, c]:
            draw.line((x0, y1, x1, y1), fill=edge_colour, width=edge_width)
        if c == 0 or not target[r, c-1]:
            draw.line((x0, y0, x0, y1), fill=edge_colour, width=edge_width)
        if c == cols-1 or not target[r, c+1]:
            draw.line((x1, y0, x1, y1), fill=edge_colour, width=edge_width)

    draw.text(
        (gx, gy + rows * CELL + 8),
        f"Target cells: {int(target.sum())} | "
        f"NoData in window: {int((raster == 0).sum())}",
        fill=(25, 25, 25),
        font=small_font,
    )

# Legend
legend_y = canvas.height - 72
draw.text(
    (30, legend_y - 25),
    "SCL classes:",
    fill=(20, 20, 20),
    font=font,
)

legend_classes = [0, 2, 3, 4, 5, 6, 8, 9, 10, 11]
x = 155

for class_id in legend_classes:
    colour = PALETTE[class_id]
    draw.rectangle(
        (x, legend_y, x + 20, legend_y + 18),
        fill=colour,
        outline=(80, 80, 80),
    )
    label = f"{class_id} {LABELS[class_id]}"
    draw.text(
        (x + 25, legend_y + 1),
        label,
        fill=(20, 20, 20),
        font=small_font,
    )
    x += 25 + int(draw.textlength(label, font=small_font)) + 18

draw.text(
    (30, canvas.height - 35),
    "Magenta outline = union of the 99 target SCL cells. "
    "Grey hatched cells = NoData / outside granule.",
    fill=(35, 35, 35),
    font=small_font,
)

image_path = OUT_DIR / "nov24_scl_neighbourhood_four_granule_comparison.png"
canvas.save(image_path)

# ------------------------------------------------------------
# Final report
# ------------------------------------------------------------

print("\n" + "=" * 65)
print("NEIGHBOURHOOD AUDIT COMPLETE")
print("=" * 65)

for granule in GRANULES:
    raster = rasters[granule]
    target = target_masks[granule]
    three = three_masks[granule]
    five = five_masks[granule]

    print(f"\n{granule}")
    for name, mask in (
        ("Target", target),
        ("3x3 union", three),
        ("5x5 union", five),
        ("5x5 surrounding only", five & ~target),
    ):
        values = raster[mask]
        counts = {
            int(k): int(v)
            for k, v in zip(*np.unique(values, return_counts=True))
        }
        print(
            f"  {name}: {len(values)} cells; "
            f"class counts {counts}"
        )

print("\nCreated:")
print(" ", summary_path)
print(" ", image_path)
print("\nNo existing audit files, source imagery, or training labels modified.")
