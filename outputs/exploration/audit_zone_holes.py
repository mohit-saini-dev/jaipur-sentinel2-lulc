import json
from shapely.geometry import shape, Polygon, mapping
from shapely.ops import transform, unary_union
from pyproj import Transformer

source = "data/study_area/jaipur_administrative_zones.geojson"
output = "outputs/exploration/jaipur_zone_holes.geojson"

with open(source, encoding="utf-8") as f:
    data = json.load(f)

forward = Transformer.from_crs(
    "EPSG:4326", "EPSG:32643", always_xy=True
).transform

reverse = Transformer.from_crs(
    "EPSG:32643", "EPSG:4326", always_xy=True
).transform

geometries = [
    transform(forward, shape(f["geometry"]))
    for f in data["features"]
]

merged = unary_union(geometries)

features = []

for i, ring in enumerate(merged.interiors, 1):
    hole = Polygon(ring)
    geographic = transform(reverse, hole)
    centroid = geographic.centroid

    features.append({
        "type": "Feature",
        "properties": {
            "Hole_ID": i,
            "Area_m2": round(hole.area, 2),
            "Longitude": round(centroid.x, 6),
            "Latitude": round(centroid.y, 6)
        },
        "geometry": mapping(geographic)
    })

result = {
    "type": "FeatureCollection",
    "features": features
}

with open(output, "w", encoding="utf-8") as f:
    json.dump(result, f)

print("Exported holes:", len(features))
print("Output:", output)
print("Largest hole (m²):", round(
    max(Polygon(r).area for r in merged.interiors), 2
))