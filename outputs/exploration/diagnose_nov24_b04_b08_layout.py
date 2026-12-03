import struct
import planetary_computer as pc
import requests
from pystac_client import Client

item_id = "S2B_MSIL2A_20241124T053049_R105_T43REK_20241124T075059"

catalog = Client.open("https://planetarycomputer.microsoft.com/api/stac/v1")
item = next(catalog.search(collections=["sentinel-2-l2a"], ids=[item_id]).items(), None)
if item is None:
    raise RuntimeError("STAC item not found")

session = requests.Session()

names = {
    256: "ImageWidth", 257: "ImageLength", 258: "BitsPerSample",
    259: "Compression", 277: "SamplesPerPixel", 284: "PlanarConfiguration",
    317: "Predictor", 322: "TileWidth", 323: "TileLength",
    324: "TileOffsets", 325: "TileByteCounts", 339: "SampleFormat"
}
type_names = {1:"BYTE", 2:"ASCII", 3:"SHORT", 4:"LONG", 5:"RATIONAL",
              7:"UNDEFINED", 11:"FLOAT", 12:"DOUBLE"}

for band in ("B04", "B08"):
    print(f"\n=== {band} TIFF HEADER ===")
    url = pc.sign_url(item.assets[band].href)
    response = session.get(
        url,
        headers={"Range": "bytes=0-65535", "Accept-Encoding": "identity"},
        timeout=60
    )
    response.raise_for_status()
    if response.status_code != 206:
        raise RuntimeError(
            f"{band}: expected HTTP 206, got {response.status_code}"
        )
    data = response.content
    if len(data) < 8:
        raise RuntimeError(f"{band}: incomplete TIFF header")

    if data[:2] != b"II" or struct.unpack("<H", data[2:4])[0] != 42:
        raise RuntimeError(f"{band}: unsupported TIFF header")

    ifd = struct.unpack("<I", data[4:8])[0]
    if ifd + 2 > len(data):
        raise RuntimeError(f"{band}: IFD offset outside downloaded header")
    count = struct.unpack("<H", data[ifd:ifd+2])[0]
    pos = ifd + 2

    print("HTTP status:", response.status_code)
    print("Bytes received:", len(data))
    print("GSD:", item.assets[band].extra_fields.get("gsd"), "m")
    print("IFD offset:", ifd)
    print("IFD entries:", count)

    for _ in range(count):
        entry = data[pos:pos+12]
        if len(entry) != 12:
            raise RuntimeError(f"{band}: truncated IFD entry at {pos}")
        tag, typ, n = struct.unpack("<HHI", entry[:8])
        if tag in names:
            raw = entry[8:12]
            if typ == 3 and n == 1:
                value = struct.unpack("<H", raw[:2])[0]
            elif typ == 4 and n == 1:
                value = struct.unpack("<I", raw)[0]
            elif typ == 1 and n == 1:
                value = raw[0]
            elif n > 1:
                value = f"count={n}, offset={struct.unpack('<I', raw)[0]}"
            else:
                value = raw.hex()
            print(f"{names[tag]:20s} {type_names.get(typ, typ):10s} {value}")
        pos += 12
