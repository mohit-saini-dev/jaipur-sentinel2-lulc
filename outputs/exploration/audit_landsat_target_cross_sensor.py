#!/usr/bin/env python3
"""Compare two Sentinel-2 disagreement footprints with Landsat 8 C2 L2 data.

Masks use pixel-centre inclusion (all_touched=False).
The comparison ring is a 90 m buffer with the target removed.
"""

import json
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from rasterio.features import geometry_mask
from rasterio.windows import from_bounds
from pyproj import Transformer
from shapely.geometry import mapping, shape
from shapely import transform as shapely_transform


ROOT = Path("data/landsat/extracted/LC08_L2SP_147041_20241126_20241202_02_T1")
GEOJSON = Path("outputs/exploration/nov24_dark_notveg_clusters.geojson")
OUT = Path("outputs/exploration/landsat_cross_sensor_audit")

BANDS = [f"SR_B{i}" for i in range(2, 8)]
SCALE = 0.0000275
OFFSET = -0.2
RING_METRES = 90

# Landsat 8 QA_PIXEL bit positions.
QA_FLAGS = {
    "fill": 0,
    "dilated_cloud": 1,
    "cirrus": 2,
    "cloud": 3,
    "cloud_shadow": 4,
    "snow": 5,
    "clear": 6,
    "water": 7,
}

CONFIDENCE = {
    "cloud_confidence": (8, 9),
    "cloud_shadow_confidence": (10, 11),
    "snow_confidence": (12, 13),
    "cirrus_confidence": (14, 15),
}

# QA_RADSAT: bits 1-6 correspond to Landsat 8 SR_B2-B7.
RADSAT_BITS = {band: bit for band, bit in zip(BANDS, range(1, 7))}
TERRAIN_OCCLUSION_BIT = 11

AEROSOL_LEVELS = {
    0: "climatology",
    1: "low",
    2: "medium",
    3: "high",
}


def raster_path(suffix):
    matches = list(ROOT.glob(f"*{suffix}.TIF"))
    if len(matches) != 1:
        raise FileNotFoundError(
            f"Expected exactly one file ending {suffix}.TIF; found {matches}"
        )
    return matches[0]


def extract_targets():
    data = json.loads(GEOJSON.read_text())
    project = Transformer.from_crs(
        "EPSG:4326", "EPSG:32643", always_xy=True
    ).transform

    # Deduplicate identical footprints, not cluster IDs or overlap-pair labels.
    unique = {}
    for feature in data["features"]:
        props = feature["properties"]
        count = props.get("pixel_count")

        if count not in (99, 126):
            continue

        geom = shapely_transform(
            shape(feature["geometry"]), project, interleaved=False
        )
        key = geom.wkb

        if key not in unique:
            unique[key] = {
                "pixel_count": count,
                "geometry": geom,
                "records": [],
            }
        elif unique[key]["pixel_count"] != count:
            raise ValueError("Same geometry has conflicting pixel_count values")

        unique[key]["records"].append({
            "cluster_id": props.get("cluster_id"),
            "overlap_pair": props.get("overlap_pair"),
        })

    targets = list(unique.values())
    counts = sorted(t["pixel_count"] for t in targets)

    if counts != [99, 126]:
        raise ValueError(
            f"Expected exactly two unique target footprints [99, 126]; got {counts}"
        )

    return targets


def make_masks(geom, window, transform):
    target = geometry_mask(
        [mapping(geom)],
        out_shape=(int(window.height), int(window.width)),
        transform=transform,
        invert=True,
        all_touched=False,
    )

    ring_geom = geom.buffer(RING_METRES).difference(geom)
    ring = geometry_mask(
        [mapping(ring_geom)],
        out_shape=(int(window.height), int(window.width)),
        transform=transform,
        invert=True,
        all_touched=False,
    )
    return target, ring


def pct(n, denominator):
    return round(100 * n / denominator, 3) if denominator else None


def summarize_region(region_name, region, common_valid,
                     band_arrays, qa_pixel, qa_radsat, aerosol):
    valid = region & common_valid
    n = int(valid.sum())

    rows = []

    for band in BANDS:
        values = band_arrays[band][valid]
        if values.size:
            rows.append({
                "region": region_name,
                "metric": band,
                "n_pixels": int(values.size),
                "mean": float(np.mean(values)),
                "median": float(np.median(values)),
                "std": float(np.std(values)),
                "min": float(np.min(values)),
                "max": float(np.max(values)),
            })

    red = band_arrays["SR_B4"][valid]
    nir = band_arrays["SR_B5"][valid]
    denom = nir + red
    usable = np.isfinite(denom) & (denom != 0)
    ndvi = (nir[usable] - red[usable]) / denom[usable]

    rows.append({
        "region": region_name,
        "metric": "NDVI",
        "n_pixels": int(ndvi.size),
        "mean": float(np.mean(ndvi)) if ndvi.size else None,
        "median": float(np.median(ndvi)) if ndvi.size else None,
        "std": float(np.std(ndvi)) if ndvi.size else None,
        "min": float(np.min(ndvi)) if ndvi.size else None,
        "max": float(np.max(ndvi)) if ndvi.size else None,
    })

    qa_valid = region & common_valid & ((qa_pixel & 1) == 0)
    q = qa_pixel[qa_valid]
    r = qa_radsat[qa_valid]
    a = aerosol[qa_valid]
    qn = int(q.size)

    qa_rows = [{
        "region": region_name,
        "category": "pixel_count",
        "class": "common_valid_and_not_fill",
        "count": qn,
        "percent": 100.0 if qn else None,
    }]

    for name, bit in QA_FLAGS.items():
        count = int(((q >> bit) & 1).sum())
        qa_rows.append({
            "region": region_name,
            "category": "QA_PIXEL_flag",
            "class": name,
            "count": count,
            "percent": pct(count, qn),
        })

    for name, (low, high) in CONFIDENCE.items():
        values = (q >> low) & 0b11
        for level in range(4):
            count = int((values == level).sum())
            qa_rows.append({
                "region": region_name,
                "category": name,
                "class": str(level),
                "count": count,
                "percent": pct(count, qn),
            })

    for band, bit in RADSAT_BITS.items():
        count = int(((r >> bit) & 1).sum())
        qa_rows.append({
            "region": region_name,
            "category": "QA_RADSAT",
            "class": f"{band}_saturated",
            "count": count,
            "percent": pct(count, qn),
        })

    terrain_count = int(((r >> TERRAIN_OCCLUSION_BIT) & 1).sum())
    qa_rows.append({
        "region": region_name,
        "category": "QA_RADSAT",
        "class": "terrain_occlusion",
        "count": terrain_count,
        "percent": pct(terrain_count, qn),
    })

    aerosol_valid = (a & (1 << 1)) != 0
    interpolated = (a & (1 << 5)) != 0
    aerosol_level = (a >> 6) & 0b11

    for name, values in [
        ("valid_aerosol_retrieval", aerosol_valid),
        ("interpolated_aerosol", interpolated),
    ]:
        count = int(values.sum())
        qa_rows.append({
            "region": region_name,
            "category": "SR_QA_AEROSOL",
            "class": name,
            "count": count,
            "percent": pct(count, qn),
        })

    for level, label in AEROSOL_LEVELS.items():
        count = int((aerosol_level == level).sum())
        qa_rows.append({
            "region": region_name,
            "category": "SR_QA_AEROSOL_level",
            "class": label,
            "count": count,
            "percent": pct(count, qn),
        })

    return rows, qa_rows, {
        "region": region_name,
        "common_valid_pixels": n,
        "qa_valid_pixels": qn,
    }


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    targets = extract_targets()

    paths = {band: raster_path(f"_{band}") for band in BANDS}
    paths.update({
        "QA_PIXEL": raster_path("_QA_PIXEL"),
        "QA_RADSAT": raster_path("_QA_RADSAT"),
        "SR_QA_AEROSOL": raster_path("_SR_QA_AEROSOL"),
    })

    spectral_rows = []
    qa_rows = []
    footprint_rows = []

    with rasterio.open(paths["SR_B2"]) as reference:
        if reference.crs.to_string() != "EPSG:32643":
            raise ValueError(f"Unexpected raster CRS: {reference.crs}")

        for name, path in paths.items():
            with rasterio.open(path) as src:
                if (
                    src.crs != reference.crs
                    or src.transform != reference.transform
                    or src.width != reference.width
                    or src.height != reference.height
                ):
                    raise ValueError(f"Raster grid mismatch: {name}")

        for target in targets:
            geom = target["geometry"]
            region_name = f"target_{target['pixel_count']}px"
            buffered = geom.buffer(RING_METRES)

            window = from_bounds(
                *buffered.bounds, transform=reference.transform
            ).round_offsets().round_lengths()

            transform = reference.window_transform(window)
            target_mask, ring_mask = make_masks(geom, window, transform)

            band_arrays = {}
            raw_valid = []

            for band in BANDS:
                with rasterio.open(paths[band]) as src:
                    dn = src.read(1, window=window)
                # USGS Collection 2 valid SR DN range; zero is fill.
                valid = (dn >= 7273) & (dn <= 43636)
                raw_valid.append(valid)
                band_arrays[band] = dn.astype("float32") * SCALE + OFFSET
                band_arrays[band][~valid] = np.nan

            common_valid = np.logical_and.reduce(raw_valid)

            with rasterio.open(paths["QA_PIXEL"]) as src:
                qa_pixel = src.read(1, window=window)
            with rasterio.open(paths["QA_RADSAT"]) as src:
                qa_radsat = src.read(1, window=window)
            with rasterio.open(paths["SR_QA_AEROSOL"]) as src:
                aerosol = src.read(1, window=window)

            # Preserve original spectral results, then add a QA-screened
            # comparison excluding fill, dilated cloud, cirrus, cloud,
            # cloud shadow, and snow flags.
            qa_exclusion_mask = sum(1 << bit for bit in (0, 1, 2, 3, 4, 5))
            qa_screened_valid = (
                common_valid & ((qa_pixel & qa_exclusion_mask) == 0)
            )

            for region_name_inner, region in [
                (region_name, target_mask),
                (f"{region_name}_ring90m", ring_mask),
            ]:
                for suffix, valid_mask in [
                    ("_all_valid", common_valid),
                    ("_qa_screened", qa_screened_valid),
                ]:
                    srows, _, _ = summarize_region(
                        region_name_inner + suffix,
                        region,
                        valid_mask,
                        band_arrays,
                        qa_pixel,
                        qa_radsat,
                        aerosol,
                    )
                    spectral_rows.extend(srows)

                _, qrows, summary = summarize_region(
                    region_name_inner,
                    region,
                    common_valid,
                    band_arrays,
                    qa_pixel,
                    qa_radsat,
                    aerosol,
                )
                qa_rows.extend(qrows)
                footprint_rows.append(summary)

            footprint_rows.append({
                "region": region_name,
                "unique_geojson_records": len(target["records"]),
                "cluster_records": json.dumps(target["records"]),
                "geometry_area_ha": geom.area / 10000,
                "target_mask_pixels": int(target_mask.sum()),
                "ring_mask_pixels": int(ring_mask.sum()),
                "ring_buffer_metres": RING_METRES,
                "mask_rule": "pixel centre; all_touched=False",
            })

            print(
                f"{region_name}: "
                f"target mask={target_mask.sum()} pixels; "
                f"ring mask={ring_mask.sum()} pixels"
            )

    pd.DataFrame(spectral_rows).to_csv(
        OUT / "spectral_statistics.csv", index=False
    )
    pd.DataFrame(qa_rows).to_csv(
        OUT / "qa_summary.csv", index=False
    )
    pd.DataFrame(footprint_rows).to_csv(
        OUT / "footprint_and_pixel_counts.csv", index=False
    )

    metadata = {
        "scene": "LC08_L2SP_147041_20241126_20241202_02_T1",
        "acquisition_date": "2024-11-26",
        "crs": "EPSG:32643",
        "bands": BANDS,
        "reflectance_scale": SCALE,
        "reflectance_offset": OFFSET,
        "valid_dn_range": [7273, 43636],
        "ring_buffer_metres": RING_METRES,
        "mask_rule": "pixel centre; all_touched=False",
        "target_deduplication": "identical projected geometry WKB",
        "limitations": [
            "Landsat 30 m pixels are much coarser than Sentinel-2 10 m pixels.",
            "A 90 m ring is a local comparison, not a matched land-cover sample.",
            "High or interpolated aerosol QA can affect surface reflectance.",
            "QA flags do not establish whether a dark target is terrain shadow.",
            "NDVI and band statistics are descriptive, not ground truth.",
        ],
    }
    (OUT / "run_metadata.json").write_text(
        json.dumps(metadata, indent=2) + "\n"
    )

    print(f"\nAudit outputs written to: {OUT}")
    print("No source rasters or raw archive files were modified.")


if __name__ == "__main__":
    main()
