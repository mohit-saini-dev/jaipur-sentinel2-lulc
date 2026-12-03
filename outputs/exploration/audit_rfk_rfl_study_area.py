import json, requests, struct, zlib
import numpy as np
import planetary_computer as pc
from pystac_client import Client
from shapely.geometry import shape
from shapely.ops import transform
from shapely import contains_xy
from pyproj import Transformer
from scipy.ndimage import maximum_filter, minimum_filter

catalog = Client.open("https://planetarycomputer.microsoft.com/api/stac/v1")
session = requests.Session()

ids = {
    "43RFK": "S2B_MSIL2A_20240528T052649_R105_T43RFK_20240528T134156",
    "43RFL": "S2B_MSIL2A_20240528T052649_R105_T43RFL_20240528T135951"
}

def prepare(item_id):
    search = catalog.search(collections=["sentinel-2-l2a"], ids=[item_id])
    item = next(search.items(), None)
    if item is None:
        raise RuntimeError(f"Missing STAC item: {item_id}")

    url = pc.sign_url(item.assets["SCL"].href)
    r = session.get(url, headers={"Range": "bytes=0-65535"}, timeout=(20,120))
    r.raise_for_status()
    h = r.content

    if h[:4] != b"II*\x00":
        raise RuntimeError("Unexpected TIFF header")

    ifd = struct.unpack_from("<I", h, 4)[0]
    n = struct.unpack_from("<H", h, ifd)[0]
    tags = {}

    for i in range(n):
        p = ifd + 2 + i * 12
        tag, typ, count, value = struct.unpack_from("<HHII", h, p)
        tags[tag] = (typ, count, value)

    def scalar(tag):
        return tags[tag][2]

    def values(tag):
        typ, count, value = tags[tag]
        if count == 1:
            return [value]
        return list(struct.unpack_from("<" + "I" * count, h, value))

    actual = tuple(scalar(t) for t in (256,257,258,259,322,323))
    if actual != (5490,5490,8,8,512,512):
        raise RuntimeError(f"Unexpected TIFF layout: {actual}")

    return url, values(324), values(325)

def read_tile(asset, row, col):
    url, offsets, counts = asset
    i = row * 11 + col
    start, size = offsets[i], counts[i]

    r = session.get(
        url,
        headers={"Range": f"bytes={start}-{start+size-1}"},
        timeout=(20,120)
    )
    r.raise_for_status()

    raw = zlib.decompress(r.content)
    if len(raw) != 512*512:
        raise RuntimeError("Unexpected decompressed tile size")

    return np.frombuffer(raw, dtype=np.uint8).reshape(512,512)

print("=== RFK-RFL STUDY-AREA DISAGREEMENT AUDIT ===")

rfk = prepare(ids["43RFK"])
rfl = prepare(ids["43RFL"])

a = np.empty((489,5490), dtype=np.uint8)
b = np.empty((489,5490), dtype=np.uint8)

for c in range(11):
    cs = c * 512
    width = min(512,5490-cs)

    # RFK rows 0-488.
    tile = read_tile(rfk,0,c)
    a[:,cs:cs+width] = tile[:489,:width]

    # RFL rows 5001-5119.
    tile = read_tile(rfl,9,c)
    b[:119,cs:cs+width] = tile[393:512,:width]

    # RFL rows 5120-5489.
    tile = read_tile(rfl,10,c)
    b[119:,cs:cs+width] = tile[:370,:width]

different = a != b
valid = (a != 0) & (b != 0)
valid_diff = different & valid

# Identify disagreements inside locally uniform 3x3 neighborhoods.
a_uniform = maximum_filter(a,size=3) == minimum_filter(a,size=3)
b_uniform = maximum_filter(b,size=3) == minimum_filter(b,size=3)
interior_diff = different & a_uniform & b_uniform

print("\n=== FULL TILE OVERLAP ===")
print("Shape:", a.shape)
print("Total pixels:", a.size)
print("Different pixels:", int(different.sum()))
print("Both-valid pixels:", int(valid.sum()))
print("Both-valid disagreements:", int(valid_diff.sum()))
print("Both-valid disagreement (%):",
      round(100*valid_diff.sum()/valid.sum(),6))
print("Interior disagreements (uniform in both):",
      int(interior_diff.sum()))

# Convert study-area polygons from WGS84 to UTM 43N.
with open(
    "data/study_area/jaipur_administrative_zones.geojson",
    encoding="utf-8-sig"
) as f:
    geojson = json.load(f)

project = Transformer.from_crs(
    "EPSG:4326","EPSG:32643",always_xy=True
).transform

# Pixel-centre coordinates in the RFK/RFL overlap.
# RFK/RFL share x origin 600000 and northing origin 3000000.
cols = 600000 + (np.arange(5490)+0.5)*20
rows = 3000000 - (np.arange(489)+0.5)*20
X,Y = np.meshgrid(cols,rows)

study_mask = np.zeros(a.shape,dtype=bool)
zone_results = []

for feature in geojson["features"]:
    props = feature.get("properties",{})
    name = (
        props.get("ZONE_NAME")
        or props.get("ZONE_NUMBER")
        or "Unnamed zone"
    )

    geom = transform(project,shape(feature["geometry"]))

    minx,miny,maxx,maxy = geom.bounds

    # Restrict point-in-polygon checks to the zone's bounding window.
    c0 = max(0,int(np.floor((minx-600000)/20)))
    c1 = min(5490,int(np.ceil((maxx-600000)/20)))
    r0 = max(0,int(np.floor((3000000-maxy)/20)))
    r1 = min(489,int(np.ceil((3000000-miny)/20)))

    if c0 >= c1 or r0 >= r1:
        continue

    xx = X[r0:r1,c0:c1]
    yy = Y[r0:r1,c0:c1]

    mask = contains_xy(geom,xx,yy)

    if not mask.any():
        continue

    study_mask[r0:r1,c0:c1] |= mask

    d = different[r0:r1,c0:c1][mask]
    vd = valid_diff[r0:r1,c0:c1][mask]
    v = valid[r0:r1,c0:c1][mask]
    interior = interior_diff[r0:r1,c0:c1][mask]

    zone_results.append({
        "name":name,
        "pixels":int(mask.sum()),
        "different":int(d.sum()),
        "both_valid":int(v.sum()),
        "valid_diff":int(vd.sum()),
        "interior":int(interior.sum())
    })

inside = study_mask
inside_valid = inside & valid
inside_diff = inside & different
inside_valid_diff = inside & valid_diff
inside_interior = inside & interior_diff

print("\n=== COMBINED 23-ZONE STUDY AREA ===")
print("Study-area pixels in overlap:",int(inside.sum()))
print("Different pixels inside study area:",int(inside_diff.sum()))
print("Both-valid pixels inside study area:",int(inside_valid.sum()))
print("Both-valid disagreements inside:",int(inside_valid_diff.sum()))
print(
    "Both-valid disagreement (%):",
    round(100*inside_valid_diff.sum()/inside_valid.sum(),6)
    if inside_valid.sum() else "N/A"
)
print("Interior disagreements inside study area:",int(inside_interior.sum()))

print("\n=== PER-ZONE RESULTS ===")
print(
    f"{'ZONE':<14} {'PIXELS':>10} {'DIFF':>8} "
    f"{'VALID DIFF':>12} {'VALID %':>10} {'INTERIOR':>10}"
)

for z in sorted(zone_results,key=lambda x:x["name"]):
    pct = (
        100*z["valid_diff"]/z["both_valid"]
        if z["both_valid"] else 0
    )
    print(
        f"{z['name']:<14} {z['pixels']:>10} "
        f"{z['different']:>8} {z['valid_diff']:>12} "
        f"{pct:>9.5f}% {z['interior']:>10}"
    )

print("\n=== CLASS TRANSITIONS INSIDE STUDY AREA ===")
pairs, counts = np.unique(
    np.stack((a[inside].ravel(), b[inside].ravel()), axis=1),
    axis=0,
    return_counts=True,
)
for (x, y), n in zip(pairs, counts):
    print(f"RFK {int(x)} -> RFL {int(y)}: {int(n)}")

print("\nNo source imagery, GeoJSON, or training data modified.")
