import csv
import json
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.features import geometry_mask
from shapely.geometry import mapping, shape
from terrain_audit_status import get_assessment_status
from shapely.ops import transform as transform_geometry

ROOT = Path(__file__).resolve().parents[2]
GEOJSON = ROOT / "outputs/exploration/nov24_dark_notveg_clusters.geojson"
OUT = ROOT / "outputs/exploration/terrain_illumination_20241124"
OUT.mkdir(parents=True, exist_ok=True)

LAYERS = {
    "slope_degrees": OUT / "slope_degrees.tif",
    "aspect_degrees": OUT / "aspect_degrees.tif",
    "hillshade_161_40": OUT / "hillshade_sun_161_40.tif",
}
SELECTED_IDS = {1, 56}

with GEOJSON.open() as f:
    features = json.load(f)["features"]

project = Transformer.from_crs(
    "EPSG:4326", "EPSG:32643", always_xy=True
).transform

selected = {}
for feature in features:
    props = feature["properties"]
    cluster_id = props["cluster_id"]
    if cluster_id in SELECTED_IDS:
        selected[cluster_id] = (
            transform_geometry(project, shape(feature["geometry"])),
            props,
        )

rows = []

for cluster_id in sorted(SELECTED_IDS):
    if cluster_id not in selected:
        raise ValueError(f"Cluster {cluster_id} not found in GeoJSON")

    geom, props = selected[cluster_id]
    ring = geom.buffer(90).difference(geom)

    for layer_name, raster_path in LAYERS.items():
        with rasterio.open(raster_path) as src:
            inside = (
                geom.intersects(
                    __import__("shapely").box(*src.bounds)
                )
            )
            data = src.read(1, masked=True)
            valid = ~np.ma.getmaskarray(data)

            if not inside:
                target = np.array([])
                surrounding = np.array([])
                status = "outside_dem_extent"
            else:
                target_mask = geometry_mask(
                    [mapping(geom)],
                    out_shape=data.shape,
                    transform=src.transform,
                    invert=True,
                    all_touched=False,
                )
                ring_mask = geometry_mask(
                    [mapping(ring)],
                    out_shape=data.shape,
                    transform=src.transform,
                    invert=True,
                    all_touched=False,
                )
                target = data.data[target_mask & valid]
                surrounding = data.data[ring_mask & valid]
                status = get_assessment_status(
                    target.size, surrounding.size
                )

            def summarize(values):
                if not values.size:
                    return {"n": 0, "mean": "", "median": "", "min": "", "max": ""}
                if layer_name == "aspect_degrees":
                    radians = np.deg2rad(values)
                    mean = np.rad2deg(
                        np.arctan2(np.sin(radians).mean(), np.cos(radians).mean())
                    ) % 360
                else:
                    mean = float(values.mean())
                return {
                    "n": int(values.size),
                    "mean": round(float(mean), 3),
                    "median": round(float(np.median(values)), 3),
                    "min": round(float(values.min()), 3),
                    "max": round(float(values.max()), 3),
                }

            t = summarize(target)
            r = summarize(surrounding)
            rows.append({
                "cluster_id": cluster_id,
                "overlap_pair": props["overlap_pair"],
                "zone": props["zone"],
                "pixel_count_sentinel2": props["pixel_count"],
                "area_ha": props["area_ha"],
                "layer": layer_name,
                "status": status,
                "target_n": t["n"],
                "target_mean": t["mean"],
                "target_median": t["median"],
                "target_min": t["min"],
                "target_max": t["max"],
                "ring_n": r["n"],
                "ring_mean": r["mean"],
                "ring_median": r["median"],
                "ring_min": r["min"],
                "ring_max": r["max"],
                "ring_distance_m": 90,
                "pixel_inclusion": "pixel_center",
            })

csv_path = OUT / "target_vs_ring_statistics.csv"
with csv_path.open("w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)

print(f"Saved: {csv_path.relative_to(ROOT)}")
for row in rows:
    print(
        f"Cluster {row['cluster_id']} | {row['layer']} | "
        f"{row['status']} | target n={row['target_n']} "
        f"mean={row['target_mean']} | ring n={row['ring_n']} "
        f"mean={row['ring_mean']}"
    )
