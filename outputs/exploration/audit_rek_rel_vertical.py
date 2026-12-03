import requests, struct, zlib
import numpy as np
import planetary_computer as pc
from pystac_client import Client

catalog = Client.open("https://planetarycomputer.microsoft.com/api/stac/v1")
session = requests.Session()

ids = {
    "43REK": "S2B_MSIL2A_20240528T052649_R105_T43REK_20240528T133758",
    "43REL": "S2B_MSIL2A_20240528T052649_R105_T43REL_20240528T135504"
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

print("=== CORRECTED REK-REL VERTICAL OVERLAP AUDIT ===")

rek = prepare(ids["43REK"])
rel = prepare(ids["43REL"])

a = np.empty((489,5490), dtype=np.uint8)
b = np.empty((489,5490), dtype=np.uint8)

for c in range(11):
    cs = c * 512
    width = min(512, 5490-cs)

    # REK rows 0-488.
    south = read_tile(rek, 0, c)
    a[:,cs:cs+width] = south[:489,:width]

    # REL rows 5001-5119: tile row 9, local rows 393-511.
    north = read_tile(rel, 9, c)
    b[:119,cs:cs+width] = north[393:512,:width]

    # REL rows 5120-5489: tile row 10, local rows 0-369.
    south = read_tile(rel, 10, c)
    b[119:,cs:cs+width] = south[:370,:width]

same = a == b
a0, b0 = a == 0, b == 0
valid = (~a0) & (~b0)
different = ~same

print("\n=== RESULTS ===")
print("Overlap shape:", a.shape)
print("Total pixels:", same.size)
print("Identical:", int(same.sum()))
print("Different:", int(different.sum()))
print("Overall disagreement (%):", round(100*different.mean(),6))
print("Both-valid pixels:", int(valid.sum()))
print("Both-valid disagreements:", int((different & valid).sum()))
print(
    "Both-valid disagreement (%):",
    round(100*(different & valid).sum()/valid.sum(),6)
    if valid.sum() else "N/A"
)
print("NoData in both:", int((a0 & b0).sum()))
print("NoData in only one:", int((a0 ^ b0).sum()))

print("\n=== CLASS TRANSITIONS ===")
pairs, counts = np.unique(
    np.stack((a.ravel(), b.ravel()), axis=1),
    axis=0,
    return_counts=True,
)

for (x, y), n in zip(pairs, counts):
    print(f"REK {int(x)} -> REL {int(y)}: {int(n)}")

print("\nNo source imagery or training data modified.")
