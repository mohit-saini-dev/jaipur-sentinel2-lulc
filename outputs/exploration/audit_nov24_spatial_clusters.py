import csv
from collections import defaultdict, Counter
from pyproj import Transformer

SOURCE = "outputs/exploration/nov24_zone13_zone15_spectral_samples.csv"
OUTPUT = "outputs/exploration/nov24_spatial_cluster_audit.txt"

transformer = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True)

groups = defaultdict(set)
residuals = []

with open(SOURCE, "r", newline="", encoding="utf-8-sig") as f:
    for row in csv.DictReader(f):
        lon = float(row["longitude"])
        lat = float(row["latitude"])
        x, y = transformer.transform(lon, lat)

        # All four MGRS tiles share a 20 m grid alignment.
        # Use pixel-centre coordinates to recover integer grid indices.
        col = round((x - 499980) / 20 - 0.5)
        grid_row = round((3000000 - y) / 20 - 0.5)

        centre_x = 499980 + (col + 0.5) * 20
        centre_y = 3000000 - (grid_row + 0.5) * 20
        residuals.append(((x - centre_x)**2 + (y - centre_y)**2)**0.5)

        cell = (grid_row, col)
        pair = row["overlap_pair"]
        zone = row["zone"]
        transition = row["transition"]

        groups[(pair, zone, "ALL")].add(cell)
        groups[(pair, zone, transition)].add(cell)

def connected_components(cells):
    remaining = set(cells)
    sizes = []

    while remaining:
        start = remaining.pop()
        stack = [start]
        size = 0

        while stack:
            r, c = stack.pop()
            size += 1

            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    if dr == 0 and dc == 0:
                        continue
                    neighbour = (r + dr, c + dc)
                    if neighbour in remaining:
                        remaining.remove(neighbour)
                        stack.append(neighbour)

        sizes.append(size)

    return sorted(sizes, reverse=True)

lines = [
    "NOVEMBER 24 — SPATIAL CLUSTER AUDIT",
    "=" * 76,
    "Connectivity: 8-neighbour (diagonal adjacency included).",
    "One SCL pixel = 20 m x 20 m = 400 m² = 0.04 ha.",
    "Clusters are computed separately for each overlap pair and zone.",
    ""
]

for key in sorted(groups):
    pair, zone, transition = key
    cells = groups[key]
    sizes = connected_components(cells)

    total = len(cells)
    singletons = sum(s == 1 for s in sizes)
    multi_pixel = sum(s for s in sizes if s >= 2)
    size_5 = sum(s for s in sizes if s >= 5)
    size_10 = sum(s for s in sizes if s >= 10)
    largest = sizes[0] if sizes else 0

    lines.append(f"{pair} | {zone} | {transition}")
    lines.append(f"  Unique disagreement pixels: {total}")
    lines.append(f"  Connected components: {len(sizes)}")
    lines.append(
        f"  Singleton components: {singletons} "
        f"({100*singletons/len(sizes):.2f}% of components)"
        if sizes else "  Singleton components: 0"
    )
    lines.append(
        f"  Pixels in clusters >=2: {multi_pixel} "
        f"({100*multi_pixel/total:.2f}% of pixels)"
        if total else "  Pixels in clusters >=2: 0"
    )
    lines.append(
        f"  Pixels in clusters >=5: {size_5} "
        f"({100*size_5/total:.2f}% of pixels)"
        if total else "  Pixels in clusters >=5: 0"
    )
    lines.append(
        f"  Pixels in clusters >=10: {size_10} "
        f"({100*size_10/total:.2f}% of pixels)"
        if total else "  Pixels in clusters >=10: 0"
    )
    lines.append(
        f"  Largest cluster: {largest} pixels "
        f"({largest*0.04:.2f} ha)"
    )
    lines.append(f"  Largest 10 cluster sizes: {sizes[:10]}")
    lines.append("")

lines.append("GRID ALIGNMENT CHECK")
lines.append("-" * 76)
lines.append(f"Coordinates processed: {len(residuals)}")
lines.append(f"Maximum distance from recovered pixel centre: {max(residuals):.4f} m")
lines.append(f"Median distance from recovered pixel centre: {sorted(residuals)[len(residuals)//2]:.4f} m")
lines.append("")
lines.append("Caution: connected clusters describe spatial arrangement, not label truth.")
lines.append("A cluster crossing a tile seam may be split between overlap-pair groups.")

report = "\n".join(lines)
with open(OUTPUT, "w", encoding="utf-8") as f:
    f.write(report)

print(report)
print(f"\nFull report saved to: {OUTPUT}")
