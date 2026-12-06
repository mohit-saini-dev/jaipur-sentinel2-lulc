import json
from pathlib import Path

path = Path("outputs/exploration/nov24_dark_notveg_clusters.geojson")

if not path.is_file():
    raise FileNotFoundError(f"Cluster GeoJSON not found: {path}")

with path.open(encoding="utf-8-sig") as f:
    data = json.load(f)

print("Feature count:", len(data["features"]))

for i, feature in enumerate(data["features"][:3], 1):
    print(f"\nFeature {i} properties:")
    for key, value in feature["properties"].items():
        print(f"  {key}: {value}")
    print("Geometry type:", feature["geometry"]["type"])
