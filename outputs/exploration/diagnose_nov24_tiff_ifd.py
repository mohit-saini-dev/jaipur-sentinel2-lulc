import struct
import planetary_computer as pc
from pystac_client import Client
import requests

item_id = "S2B_MSIL2A_20241124T053049_R105_T43REK_20241124T075059"

catalog = Client.open("https://planetarycomputer.microsoft.com/api/stac/v1")
item = next(catalog.search(collections=["sentinel-2-l2a"], ids=[item_id]).items(), None)
if item is None:
    raise RuntimeError("STAC item not found")

url = pc.sign_url(item.assets["SCL"].href)
response = requests.get(
    url,
    headers={"Range": "bytes=0-65535", "Accept-Encoding": "identity"},
    timeout=60
)
response.raise_for_status()
if response.status_code != 206:
    raise RuntimeError(
        f"Expected HTTP 206 Partial Content, got {response.status_code}"
    )

header = response.content
if len(header) < 8:
    raise RuntimeError(f"Incomplete TIFF header: {len(header)} bytes")

if header[:2] != b"II":
    raise RuntimeError(f"Expected little-endian TIFF, got {header[:2]!r}")

print("HTTP status:", response.status_code)
print("Bytes received:", len(header))
print("TIFF byte order:", header[:2])
print("TIFF magic:", struct.unpack("<H", header[2:4])[0])

ifd_offset = struct.unpack("<I", header[4:8])[0]
count = struct.unpack("<H", header[ifd_offset:ifd_offset+2])[0]
print("IFD offset:", ifd_offset)
print("IFD entries:", count)

type_names = {
    1: "BYTE", 2: "ASCII", 3: "SHORT", 4: "LONG",
    5: "RATIONAL", 6: "SBYTE", 7: "UNDEFINED",
    8: "SSHORT", 9: "SLONG", 10: "SRATIONAL",
    11: "FLOAT", 12: "DOUBLE"
}

pos = ifd_offset + 2
print("\nTAG | TYPE | COUNT | VALUE/OFFSET | RAW LENGTH")
for _ in range(count):
    entry = header[pos:pos+12]
    if len(entry) != 12:
        print("Truncated IFD entry at", pos, "length", len(entry))
        break

    tag, typ, n = struct.unpack("<HHI", entry[:8])
    value_field = entry[8:12]
    sizes = {1:1, 2:1, 3:2, 4:4, 5:8, 6:1, 7:1,
             8:2, 9:4, 10:8, 11:4, 12:8}
    size = sizes.get(typ)
    if size is None:
        raw_len = "unknown type"
    elif size*n <= 4:
        raw_len = 4
    else:
        offset = struct.unpack("<I", value_field)[0]
        raw_len = len(header[offset:offset+size*n])

    print(tag, "|", type_names.get(typ, typ), "|", n, "|",
          value_field.hex(), "|", raw_len)
    pos += 12
