import csv
import math
from collections import defaultdict
from statistics import median

SOURCE = r"outputs/exploration/nov24_zone13_zone15_spectral_samples.csv"
OUTPUT = r"outputs/exploration/nov24_transition_spectral_audit.txt"

def percentile(values, p):
    values = sorted(values)
    if not values:
        return float("nan")
    position = (len(values) - 1) * p
    low = math.floor(position)
    high = math.ceil(position)
    if low == high:
        return values[low]
    return values[low] + (values[high] - values[low]) * (position - low)

def fmt(value):
    return f"{value:.5f}" if math.isfinite(value) else "NA"

groups = defaultdict(list)
class_sides = defaultdict(list)

with open(SOURCE, "r", newline="", encoding="utf-8-sig") as f:
    for row in csv.DictReader(f):
        pair = row["overlap_pair"]
        zone = row["zone"]
        transition = row["transition"]

        record = {
            "red_a": float(row["red_dn_a_2x2_mean"]),
            "nir_a": float(row["nir_dn_a_2x2_mean"]),
            "ndvi_a": float(row["ndvi_a_dn_proxy"]),
            "red_b": float(row["red_dn_b_2x2_mean"]),
            "nir_b": float(row["nir_dn_b_2x2_mean"]),
            "ndvi_b": float(row["ndvi_b_dn_proxy"]),
            "abs_delta": float(row["absolute_ndvi_difference"]),
            "delta": float(row["ndvi_difference_a_minus_b"]),
            "scl_a": int(row["scl_a"]),
            "scl_b": int(row["scl_b"]),
        }

        groups[(pair, zone, transition)].append(record)

        class_sides[(pair, zone, record["scl_a"])].append(
            (record["red_a"], record["nir_a"], record["ndvi_a"])
        )
        class_sides[(pair, zone, record["scl_b"])].append(
            (record["red_b"], record["nir_b"], record["ndvi_b"])
        )

lines = []
lines.append("NOVEMBER 24 — TRANSITION-WISE SPECTRAL AUDIT")
lines.append("=" * 76)
lines.append("Values are raw-DN spectral proxies, not calibrated reflectance.")
lines.append("A/B refer to the two granules in each overlap pair.")
lines.append("")

for (pair, zone, transition), records in sorted(groups.items()):
    red_a = [r["red_a"] for r in records]
    nir_a = [r["nir_a"] for r in records]
    ndvi_a = [r["ndvi_a"] for r in records]
    red_b = [r["red_b"] for r in records]
    nir_b = [r["nir_b"] for r in records]
    ndvi_b = [r["ndvi_b"] for r in records]
    abs_delta = [r["abs_delta"] for r in records]
    signed_delta = [r["delta"] for r in records]

    lines.append(f"{pair} | {zone} | {transition} | n={len(records)}")
    lines.append(
        f"  A: red median={median(red_a):.1f}, "
        f"NIR median={median(nir_a):.1f}, NDVI median={median(ndvi_a):.5f}"
    )
    lines.append(
        f"  B: red median={median(red_b):.1f}, "
        f"NIR median={median(nir_b):.1f}, NDVI median={median(ndvi_b):.5f}"
    )
    lines.append(
        f"  Paired NDVI: signed median={median(signed_delta):.5f}, "
        f"absolute median={median(abs_delta):.5f}, "
        f"absolute P90={percentile(abs_delta, 0.90):.5f}"
    )
    lines.append("")

lines.append("")
lines.append("CLASS-CONDITIONED SPECTRAL VALUES")
lines.append("=" * 76)
lines.append("Each side is grouped by the SCL class assigned by that same granule.")
lines.append("These are disagreement locations only, not representative class samples.")
lines.append("")

for (pair, zone, scl_class), values in sorted(class_sides.items()):
    red = [v[0] for v in values]
    nir = [v[1] for v in values]
    ndvi = [v[2] for v in values]
    lines.append(
        f"{pair} | {zone} | SCL {scl_class} | n={len(values)} | "
        f"red median={median(red):.1f} | "
        f"NIR median={median(nir):.1f} | "
        f"NDVI median={median(ndvi):.5f}"
    )

lines.append("")
lines.append("INTERPRETATION CAUTIONS")
lines.append("- SCL 2 is dark-area pixels; SCL 4 is vegetation; SCL 5 is not-vegetated.")
lines.append("- A/B measurements are paired observations of the same locations.")
lines.append("- Similar NDVI does not establish which SCL label is correct.")
lines.append("- Raw-DN NDVI is comparative only until BOA offsets are checked.")

report = "\n".join(lines)
with open(OUTPUT, "w", encoding="utf-8") as f:
    f.write(report)

print(report)
print(f"\nFull report saved to: {OUTPUT}")
