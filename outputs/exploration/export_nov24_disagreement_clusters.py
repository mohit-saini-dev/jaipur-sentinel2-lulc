import csv
import json
from collections import defaultdict
from shapely.geometry import box, mapping
from shapely.ops import unary_union, transform
from pyproj import Transformer

SOURCE = r"outputs/exploration/nov24_zone13_zone15_spectral_samples.csv"
GEOJSON_OUT = r"outputs/exploration/nov24_dark_notveg_clusters.geojson"
CSV_OUT = r"outputs/exploration/nov24_dark_notveg_cluster_summary.csv"

to_utm = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True)
to_wgs84 = Transformer.from_crs("EPSG:32643", "EPSG:4326", always_xy=True)

groups = defaultdict(set)

with open(SOURCE, newline="", encoding="utf-8-sig") as f:
    for row in csv.DictReader(f):
        if row["transition"] not in ("2->5", "5->2"):
            continue

        x, y = to_utm.transform(
            float(row["longitude"]),
            float(row["latitude"])
        )

        col = round((x - 499980) / 20 - 0.5)
        grid_row = round((3000000 - y) / 20 - 0.5)

        groups[
            (row["overlap_pair"], row["zone"], row["transition"])
        ].add((grid_row, col))

def components(cells):
    remaining = set(cells)
    result = []

    while remaining:
        start = remaining.pop()
        stack = [start]
        component = [start]

        while stack:
            r, c = stack.pop()

            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    if dr == 0 and dc == 0:
                        continue

                    neighbour = (r + dr, c + dc)

                    if neighbour in remaining:
                        remaining.remove(neighbour)
                        stack.append(neighbour)
                        component.append(neighbour)

        result.append(component)

    return sorted(result, key=len, reverse=True)

features = []
summary = []
cluster_number = 0

for (pair, zone, transition), cells in sorted(groups.items()):
    found = components(cells)

    for rank, component in enumerate(found, start=1):
        cluster_number += 1
        count = len(component)
        area_ha = count * 0.04

        summary.append({
            "cluster_id": cluster_number,
            "overlap_pair": pair,
            "zone": zone,
            "transition": transition,
            "rank_within_group": rank,
            "pixel_count": count,
            "area_ha": round(area_ha, 4),
            "mapped": count >= 5
        })

        if count < 5:
            continue

        squares = []

        for r, c in component:
            xmin = 499980 + c * 20
            xmax = xmin + 20
            ymax = 3000000 - r * 20
            ymin = ymax - 20
            squares.append(box(xmin, ymin, xmax, ymax))

        footprint = unary_union(squares)
        geographic = transform(to_wgs84.transform, footprint)

        features.append({
            "type": "Feature",
            "properties": {
                "cluster_id": cluster_number,
                "overlap_pair": pair,
                "zone": zone,
                "transition": transition,
                "rank": rank,
                "pixel_count": count,
                "area_ha": round(area_ha, 4)
            },
            "geometry": mapping(geographic)
        })

geojson = {
    "type": "FeatureCollection",
    "name": "November 24 SCL disagreement clusters",
    "features": features
}

with open(GEOJSON_OUT, "w", encoding="utf-8") as f:
    json.dump(geojson, f)

with open(CSV_OUT, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=list(summary[0].keys()))
    writer.writeheader()
    writer.writerows(summary)

print("=== SPATIAL CLUSTER EXPORT ===")
print(f"Groups processed: {len(groups)}")
print(f"Total connected components: {len(summary)}")
print(f"Clusters exported (>=5 pixels): {len(features)}")
print(f"Total pixels represented in exported clusters: {sum(x['pixel_count'] for x in summary if x['mapped'])}")
print(f"GeoJSON: {GEOJSON_OUT}")
print(f"CSV: {CSV_OUT}")

print("\n=== LARGEST EXPORTED CLUSTERS ===")
for item in sorted(
    (x for x in summary if x["mapped"]),
    key=lambda x: x["pixel_count"],
    reverse=True
)[:15]:
    print(
        f'{item["overlap_pair"]:8} | {item["zone"]:8} | '
        f'{item["transition"]:4} | {item["pixel_count"]:4} pixels | '
        f'{item["area_ha"]:.2f} ha'
    )
