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
    "43REK": "S2B_MSIL2A_20240528T052649_R105_T43REK_20240528T133758",
    "43REL": "S2B_MSIL2A_20240528T052649_R105_T43REL_20240528T135504",
    "43RFK": "S2B_MSIL2A_20240528T052649_R105_T43RFK_20240528T134156",
    "43RFL": "S2B_MSIL2A_20240528T052649_R105_T43RFL_20240528T135951"
}

def prepare(item_id):
    search = catalog.search(collections=["sentinel-2-l2a"], ids=[item_id])
    item = next(search.items(), None)
    if item is None:
        raise RuntimeError(f"Missing item: {item_id}")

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
        raise RuntimeError("Unexpected tile size")

    return np.frombuffer(raw, dtype=np.uint8).reshape(512,512)

def read_window(asset, r0, r1, c0, c1):
    """Read a pixel window using TIFF tile coordinates; end indices exclusive."""
    out = np.empty((r1-r0,c1-c0), dtype=np.uint8)

    for tr in range(r0//512, (r1-1)//512+1):
        for tc in range(c0//512, (c1-1)//512+1):
            tile = read_tile(asset,tr,tc)

            gr0 = max(r0,tr*512)
            gr1 = min(r1,(tr+1)*512)
            gc0 = max(c0,tc*512)
            gc1 = min(c1,(tc+1)*512)

            out[
                gr0-r0:gr1-r0,
                gc0-c0:gc1-c0
            ] = tile[
                gr0-tr*512:gr1-tr*512,
                gc0-tc*512:gc1-tc*512
            ]

    return out

print("=== PREPARING FOUR MAY 2024 SCL ASSETS ===")
assets = {name:prepare(item_id) for name,item_id in ids.items()}
print("All four TIFF layouts validated.")

# All diagonal intersections occupy the same projected 489 x 489
# footprint: x=600000..609780, y=2990220..3000000.
# Pixel centres are used for point-in-polygon tests.

pairs = [
    {
        "name":"REK-RFL",
        "west":("43REK",0,489,5001,5490),
        "east":("43RFL",5001,5490,0,489)
    },
    {
        "name":"REL-RFK",
        "west":("43REL",5001,5490,5001,5490),
        "east":("43RFK",0,489,0,489)
    }
]

with open(
    "data/study_area/jaipur_administrative_zones.geojson",
    encoding="utf-8-sig"
) as f:
    geojson = json.load(f)

project = Transformer.from_crs(
    "EPSG:4326","EPSG:32643",always_xy=True
).transform

zone_geometries = []
for feature in geojson["features"]:
    props = feature.get("properties",{})
    name = (
        props.get("ZONE_NAME")
        or props.get("ZONE_NUMBER")
        or "Unnamed zone"
    )
    geom = transform(project,shape(feature["geometry"]))
    zone_geometries.append((name,geom))

x = 600000 + (np.arange(489)+0.5)*20
y = 3000000 - (np.arange(489)+0.5)*20
X,Y = np.meshgrid(x,y)

study_mask = np.zeros((489,489),dtype=bool)
zone_masks = []

for name,geom in zone_geometries:
    mask = contains_xy(geom,X,Y)
    if mask.any():
        study_mask |= mask
        zone_masks.append((name,mask))

print("\n=== DIAGONAL OVERLAP RESULTS ===")

for pair in pairs:
    name = pair["name"]
    west = pair["west"]
    east = pair["east"]

    a = read_window(
        assets[west[0]],west[1],west[2],west[3],west[4]
    )
    b = read_window(
        assets[east[0]],east[1],east[2],east[3],east[4]
    )

    if a.shape != (489,489) or b.shape != (489,489):
        raise RuntimeError(f"{name}: unexpected overlap shape")

    different = a != b
    valid = (a != 0) & (b != 0)
    valid_diff = different & valid

    a_uniform = maximum_filter(a,size=3) == minimum_filter(a,size=3)
    b_uniform = maximum_filter(b,size=3) == minimum_filter(b,size=3)
    interior = different & a_uniform & b_uniform

    inside = study_mask
    inside_valid = inside & valid
    inside_diff = inside & different
    inside_valid_diff = inside & valid_diff
    inside_interior = inside & interior

    print(f"\n--- {name} ---")
    print("Overlap shape:",a.shape)
    print("Total pixels:",a.size)
    print("Different:",int(different.sum()))
    print("Both-valid:",int(valid.sum()))
    print("Both-valid disagreements:",int(valid_diff.sum()))
    print(
        "Both-valid disagreement (%):",
        round(100*valid_diff.sum()/valid.sum(),6)
        if valid.sum() else "N/A"
    )
    print("NoData in both:",int(((a==0)&(b==0)).sum()))
    print("NoData in only one:",int(((a==0)^(b==0)).sum()))
    print("Interior disagreements:",int(interior.sum()))

    print("\nStudy-area intersection:")
    print("Study pixels:",int(inside.sum()))
    print("Different inside:",int(inside_diff.sum()))
    print("Both-valid inside:",int(inside_valid.sum()))
    print("Both-valid disagreements inside:",int(inside_valid_diff.sum()))
    print(
        "Study-area disagreement (%):",
        round(100*inside_valid_diff.sum()/inside_valid.sum(),6)
        if inside_valid.sum() else "N/A"
    )
    print("Interior disagreements inside:",int(inside_interior.sum()))

    print("\nPer-zone disagreements:")
    for zone_name,mask in zone_masks:
        n = int(mask.sum())
        d = int((mask & valid_diff).sum())
        if n:
            print(f"{zone_name}: {d} / {n} pixels")

    print("\nClass transitions inside study area:")
    transition_pairs, transition_counts = np.unique(
        np.stack((a[inside].ravel(), b[inside].ravel()), axis=1),
        axis=0,
        return_counts=True,
    )
    for (av, bv), n in zip(transition_pairs, transition_counts):
        print(f"{int(av)} -> {int(bv)}: {int(n)}")

print("\nBoth diagonal overlap audits completed.")
print("No source imagery, GeoJSON, or training data modified.")
