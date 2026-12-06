import json
from pathlib import Path
from shapely.geometry import shape

path = Path("outputs/exploration/nov24_dark_notveg_clusters.geojson")

if not path.is_file():
    raise FileNotFoundError(f"Cluster GeoJSON not found: {path}")

with path.open(encoding="utf-8") as f:
    data = json.load(f)

features = sorted(
    data["features"],
    key=lambda feature: feature["properties"]["pixel_count"],
    reverse=True
)

print("=== LARGEST DISAGREEMENT CLUSTER LOCATIONS ===")

for feature in features[:20]:
    geom = shape(feature["geometry"])
    centre = geom.centroid
    bounds = geom.bounds
    p = feature["properties"]

    print(
        f'\nCluster {p["cluster_id"]} | '
        f'{p["overlap_pair"]} | {p["zone"]} | {p["transition"]}'
    )
    print(
        f'Pixels: {p["pixel_count"]} | '
        f'Area: {p["area_ha"]:.2f} ha'
    )
    print(f'Centroid: longitude={centre.x:.7f}, latitude={centre.y:.7f}')
    print(
        f'Bounds: lon {bounds[0]:.7f} to {bounds[2]:.7f}, '
        f'lat {bounds[1]:.7f} to {bounds[3]:.7f}'
    )
