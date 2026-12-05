import csv
import struct
import zlib
from collections import defaultdict
from pathlib import Path

import numpy as np
import requests
import planetary_computer as pc
from pystac_client import Client
from pyproj import Transformer

SCL_CSV = Path(
    "outputs/exploration/repeated_99px_oct_nov_four_granule_scl_audit.csv"
)
OUT_CSV = Path(
    "outputs/exploration/repeated_99px_oct_nov_spectral_audit.csv"
)

ITEMS = {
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

ORIGINS = {
    "REK": (499980.0, 3000000.0),
    "REL": (499980.0, 3100020.0),
    "RFK": (600000.0, 3000000.0),
    "RFL": (600000.0, 3100020.0),
}

BANDS = ("B02", "B03", "B04", "B08")
TILE = 512
RASTER = 10980
TILES_PER_ROW = 22
BITS = 15
EXPECTED_BYTES = TILE * TILE * BITS // 8
BASELINE_EXPECTED = "05.11"

session = requests.Session()
session.headers.update({
    "User-Agent": "Jaipur-Sentinel2-LULC-spectral-audit/1.0"
})

layouts = {}
tile_cache = {}
asset_urls = {}
metadata = {}


def parse_values(header, entry):
    if len(entry) != 12:
        raise ValueError("Incomplete TIFF IFD entry")

    tag, typ, count = struct.unpack("<HHI", entry[:8])
    field = entry[8:12]
    sizes = {1: 1, 3: 2, 4: 4}

    if typ not in sizes or count < 1:
        raise ValueError(f"Unsupported TIFF field: tag={tag}, type={typ}")

    size = sizes[typ] * count

    if size <= 4:
        raw = field[:size]
    else:
        offset = struct.unpack("<I", field)[0]
        end = offset + size
        if end > len(header):
            raise ValueError(f"TIFF tag {tag} exceeds downloaded header")
        raw = header[offset:end]

    if len(raw) != size:
        raise ValueError(f"Incomplete TIFF tag {tag}")

    fmt = {1: "B", 3: "H", 4: "I"}[typ]
    return list(struct.unpack("<" + fmt * count, raw))


def get_layout(date, granule, band):
    key = (date, granule, band)
    if key in layouts:
        return layouts[key]

    response = session.get(
        asset_urls[key],
        headers={
            "Range": "bytes=0-65535",
            "Accept-Encoding": "identity",
        },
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
            f"{granule} {band}: unexpected Content-Range {content_range}"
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
        raise ValueError(f"{granule} {band}: invalid IFD offset")

    count = struct.unpack("<H", header[ifd:ifd + 2])[0]
    if ifd + 2 + count * 12 + 4 > len(header):
        raise ValueError(f"{granule} {band}: truncated TIFF IFD")

    needed = {256, 257, 258, 259, 277, 284, 317, 322, 323, 324, 325, 339}
    tags = {}
    pos = ifd + 2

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
        raise ValueError(
            f"Unexpected TIFF layout for {granule} {band}: {layout}"
        )

    layouts[key] = layout
    return layout


def decode_tile(date, granule, band, tile_index):
    key = (date, granule, band, tile_index)
    if key in tile_cache:
        return tile_cache[key]

    layout = get_layout(date, granule, band)
    offset = layout["offsets"][tile_index]
    bytecount = layout["bytecounts"][tile_index]
    end = offset + bytecount - 1

    response = session.get(
        asset_urls[(date, granule, band)],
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
            f"unexpected Content-Range {content_range}"
        )

    payload = response.content
    if len(payload) != bytecount:
        raise RuntimeError(
            f"{granule} {band} tile {tile_index}: "
            f"expected {bytecount} bytes, got {len(payload)}"
        )

    try:
        raw = zlib.decompress(payload)
    except zlib.error:
        raw = zlib.decompress(payload, -15)

    if len(raw) != EXPECTED_BYTES:
        raise RuntimeError(
            f"{granule} {band} tile {tile_index}: "
            f"decoded {len(raw)} bytes, expected {EXPECTED_BYTES}"
        )

    bits = np.unpackbits(
        np.frombuffer(raw, dtype=np.uint8),
        bitorder="big",
    ).reshape(-1, 15)

    weights = 1 << np.arange(14, -1, -1, dtype=np.uint32)
    values = (bits @ weights).astype(np.uint16).reshape(TILE, TILE)

    tile_cache[key] = values
    return values


def read_window_2x2(date, granule, band, row0, col0):
    row1 = row0 + 2
    col1 = col0 + 2

    if row0 < 0 or col0 < 0 or row1 > RASTER or col1 > RASTER:
        raise ValueError(
            f"2x2 window outside {granule}: row={row0}, col={col0}"
        )

    output = np.zeros((2, 2), dtype=np.uint16)

    first_tr = row0 // TILE
    last_tr = (row1 - 1) // TILE
    first_tc = col0 // TILE
    last_tc = (col1 - 1) // TILE

    for tr in range(first_tr, last_tr + 1):
        for tc in range(first_tc, last_tc + 1):
            tile_index = tr * TILES_PER_ROW + tc
            tile = decode_tile(date, granule, band, tile_index)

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


def stats(values, valid):
    selected = values[valid]
    if selected.size == 0:
        return {
            "n": 0,
            "min": None,
            "max": None,
            "mean": None,
            "median": None,
        }

    return {
        "n": int(selected.size),
        "min": float(np.min(selected)),
        "max": float(np.max(selected)),
        "mean": float(np.mean(selected)),
        "median": float(np.median(selected)),
    }


def main():
    if not SCL_CSV.is_file():
        raise FileNotFoundError(SCL_CSV)

    with SCL_CSV.open("r", newline="", encoding="utf-8-sig") as f:
        source_rows = list(csv.DictReader(f))

    required = {
        "date", "granule", "sample_id",
        "easting_m", "northing_m", "scl_class", "scl_label",
    }
    if not source_rows or not required.issubset(source_rows[0]):
        raise ValueError(
            f"Input CSV missing required columns: {required}"
        )

    grouped = defaultdict(dict)
    for row in source_rows:
        key = (row["date"], row["granule"])
        sample_id = row["sample_id"]
        if sample_id in grouped[key]:
            raise ValueError(f"Duplicate sample {sample_id} in {key}")
        grouped[key][sample_id] = row

    expected_groups = {
        (date, granule)
        for date in ITEMS
        for granule in ITEMS[date]
    }

    if set(grouped) != expected_groups:
        raise ValueError(
            f"Unexpected date/granule groups: {sorted(grouped)}"
        )

    sample_ids = None
    for key, records in grouped.items():
        if len(records) != 99:
            raise ValueError(f"{key}: expected 99 samples, got {len(records)}")
        ids = set(records)
        if sample_ids is None:
            sample_ids = ids
        elif ids != sample_ids:
            raise ValueError(f"Sample IDs differ in group {key}")

    print("Input SCL observations:", len(source_rows))
    print("Unique geographic sample IDs:", len(sample_ids))
    print("Date/granule groups:", len(grouped))

    catalog = Client.open(
        "https://planetarycomputer.microsoft.com/api/stac/v1"
    )

    print("\n=== OPENING STAC ITEMS ===")
    for date, granules in ITEMS.items():
        for granule, item_id in granules.items():
            item = next(
                catalog.search(
                    collections=["sentinel-2-l2a"],
                    ids=[item_id],
                ).items(),
                None,
            )
            if item is None:
                raise RuntimeError(f"STAC item not found: {item_id}")

            baseline = item.properties.get("s2:processing_baseline")
            factor = item.properties.get("s2:reflectance_conversion_factor")

            if baseline != BASELINE_EXPECTED:
                raise ValueError(
                    f"{item_id}: expected baseline {BASELINE_EXPECTED}, "
                    f"got {baseline}"
                )
            if factor is None:
                raise ValueError(f"{item_id}: missing conversion factor")

            metadata[(date, granule)] = {
                "baseline": baseline,
                "factor": factor,
            }

            for band in BANDS:
                asset = item.assets.get(band)
                if asset is None:
                    raise ValueError(f"{item_id}: missing {band} asset")

                transform = asset.extra_fields.get("proj:transform")
                shape = asset.extra_fields.get("proj:shape")
                gsd = asset.extra_fields.get("gsd")

                expected_x, expected_y = ORIGINS[granule]
                expected_transform = [
                    10.0, 0.0, expected_x,
                    0.0, -10.0, expected_y,
                ]

                if transform != expected_transform:
                    raise ValueError(
                        f"{item_id} {band}: unexpected transform {transform}"
                    )
                if shape != [RASTER, RASTER] or gsd != 10:
                    raise ValueError(
                        f"{item_id} {band}: unexpected shape/GSD "
                        f"{shape}/{gsd}"
                    )

                asset_urls[(date, granule, band)] = pc.sign_url(
                    asset.href
                )

    # Confirm every granule uses the same coordinates for each sample.
    reference_coordinates = {}
    for (date, granule), records in grouped.items():
        for sample_id, row in records.items():
            coords = (
                float(row["easting_m"]),
                float(row["northing_m"]),
            )
            if sample_id not in reference_coordinates:
                reference_coordinates[sample_id] = coords
            else:
                ref = reference_coordinates[sample_id]
                if (
                    abs(coords[0] - ref[0]) > 0.05
                    or abs(coords[1] - ref[1]) > 0.05
                ):
                    raise ValueError(
                        f"Coordinate mismatch for {sample_id}: "
                        f"{coords} vs {ref}"
                    )

    output_rows = []
    total_samples = 0

    print("\n=== SAMPLING 2x2 BLOCKS ===")

    for date, granules in ITEMS.items():
        for granule in granules:
            records = grouped[(date, granule)]
            gx, gy = ORIGINS[granule]
            factor = metadata[(date, granule)]["factor"]

            print(
                f"\n{date} {granule}: "
                f"baseline={metadata[(date, granule)]['baseline']}, "
                f"STAC factor={factor}"
            )

            for sample_id in sorted(records):
                row = records[sample_id]
                easting = float(row["easting_m"])
                northing = float(row["northing_m"])

                col_position = (easting - gx) / 10.0
                row_position = (gy - northing) / 10.0

                # A 20 m SCL pixel centre must fall between its
                # corresponding 2x2 group of 10 m pixels.
                if (
                    abs(col_position - round(col_position)) > 1e-3
                    or abs(row_position - round(row_position)) > 1e-3
                    or round(col_position) % 2 != 1
                    or round(row_position) % 2 != 1
                ):
                    raise ValueError(
                        f"{date} {granule} {sample_id}: "
                        "10 m / 20 m grid alignment check failed "
                        f"(col={col_position}, row={row_position})"
                    )

                col0 = int(round(col_position)) - 1
                row0 = int(round(row_position)) - 1

                band_arrays = {}
                band_reflectance = {}

                result = {
                    "date": date,
                    "granule": granule,
                    "sample_id": sample_id,
                    "longitude": row["longitude"],
                    "latitude": row["latitude"],
                    "easting_m": easting,
                    "northing_m": northing,
                    "scl_class": row["scl_class"],
                    "scl_label": row["scl_label"],
                    "processing_baseline": metadata[(date, granule)]["baseline"],
                    "stac_reflectance_conversion_factor": factor,
                    "band_block_pixels": 4,
                }

                for band in BANDS:
                    values = read_window_2x2(
                        date, granule, band, row0, col0
                    )
                    valid = values > 0

                    # Sentinel-2 L2A PB 05.11 BOA reflectance conversion.
                    reflectance = np.full((2, 2), np.nan, dtype=np.float64)
                    reflectance[valid] = (
                        values[valid].astype(np.float64) - 1000.0
                    ) / 10000.0

                    dn_stats = stats(values.astype(np.float64), valid)
                    refl_stats = stats(
                        reflectance,
                        np.isfinite(reflectance),
                    )

                    result[f"{band}_valid_n"] = dn_stats["n"]
                    result[f"{band}_DN_min"] = dn_stats["min"]
                    result[f"{band}_DN_max"] = dn_stats["max"]
                    result[f"{band}_DN_mean"] = dn_stats["mean"]
                    result[f"{band}_DN_median"] = dn_stats["median"]
                    result[f"{band}_BOA_mean"] = refl_stats["mean"]
                    result[f"{band}_BOA_median"] = refl_stats["median"]

                    band_arrays[band] = values
                    band_reflectance[band] = reflectance

                red = band_reflectance["B04"]
                nir = band_reflectance["B08"]
                paired_valid = (
                    np.isfinite(red)
                    & np.isfinite(nir)
                    & ((nir + red) != 0)
                )

                ndvi = np.full((2, 2), np.nan, dtype=np.float64)
                ndvi[paired_valid] = (
                    nir[paired_valid] - red[paired_valid]
                ) / (
                    nir[paired_valid] + red[paired_valid]
                )

                ndvi_stats = stats(ndvi, paired_valid)
                result["NDVI_valid_pairs"] = ndvi_stats["n"]
                result["NDVI_min"] = ndvi_stats["min"]
                result["NDVI_max"] = ndvi_stats["max"]
                result["NDVI_mean"] = ndvi_stats["mean"]
                result["NDVI_median"] = ndvi_stats["median"]

                result["B04_B08_joint_valid_n"] = int(
                    np.count_nonzero(
                        (band_arrays["B04"] > 0)
                        & (band_arrays["B08"] > 0)
                    )
                )

                output_rows.append(result)
                total_samples += 1

            print(f"  sampled {len(records)} locations")

    if total_samples != 792:
        raise RuntimeError(
            f"Expected 792 sample-granule observations, got {total_samples}"
        )

    fields = list(output_rows[0].keys())
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)

    with OUT_CSV.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(output_rows)

    print("\n=== AUDIT COMPLETE ===")
    print("Output:", OUT_CSV)
    print("Rows:", len(output_rows))
    print("Expected rows: 792")
    print("Decoded TIFF tiles:", len(tile_cache))
    print("TIFF layouts validated:", len(layouts))
    print("NoData rule: DN = 0")
    print("BOA conversion: (DN - 1000) / 10000")
    print("NDVI: paired 10 m B04/B08 pixels")
    print("No source imagery, training labels, or existing outputs modified.")


if __name__ == "__main__":
    main()
