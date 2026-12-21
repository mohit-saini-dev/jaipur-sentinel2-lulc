"""Generate reproducible, spatially distributed Jaipur candidate points."""

import numpy as np
import geopandas as gpd
import rasterio
from shapely.geometry import Point, box

from candidate_sampling_config import (
    MIN_ZONE_OVERLAP_KM2,
    PLANNING_ZONES_PATH,
    RASTER_PATH,
    RANDOM_SEED,
    TARGET_CANDIDATE_COUNT,
    ZONE_NAME_FIELD,
)


def allocate_candidates(zone_areas, target_count):
    """Allocate at least one candidate per eligible zone, by area."""
    if not zone_areas:
        raise ValueError("No eligible planning zones")

    if target_count < len(zone_areas):
        raise ValueError("Target count must cover every eligible zone")

    total_area = sum(zone_areas.values())
    exact = {
        name: area / total_area * target_count
        for name, area in zone_areas.items()
    }

    allocation = {
        name: max(1, int(value))
        for name, value in exact.items()
    }

    while sum(allocation.values()) > target_count:
        removable = [
            name for name in allocation
            if allocation[name] > 1
        ]
        name = max(
            removable,
            key=lambda item: allocation[item] - exact[item],
        )
        allocation[name] -= 1

    while sum(allocation.values()) < target_count:
        name = max(
            exact,
            key=lambda item: exact[item] - allocation[item],
        )
        allocation[name] += 1

    return allocation


def sample_points(geometry, count, rng):
    """Sample uniformly distributed points inside a polygon."""
    min_x, min_y, max_x, max_y = geometry.bounds
    points = []
    attempts = 0
    max_attempts = max(10000, count * 1000)

    while len(points) < count and attempts < max_attempts:
        x = rng.uniform(min_x, max_x)
        y = rng.uniform(min_y, max_y)
        point = Point(x, y)

        if geometry.contains(point):
            points.append(point)

        attempts += 1

    if len(points) != count:
        raise RuntimeError(
            f"Could not generate {count} points inside geometry"
        )

    return points


def generate_candidate_points():
    """Generate candidate points without assigning land-cover labels."""
    zones = gpd.read_file(PLANNING_ZONES_PATH)

    if zones.crs is None:
        raise ValueError("Planning zones have no CRS")

    if ZONE_NAME_FIELD not in zones.columns:
        raise ValueError(f"Missing field: {ZONE_NAME_FIELD}")

    with rasterio.open(RASTER_PATH) as src:
        if src.crs is None:
            raise ValueError("Raster has no CRS")

        raster_crs = src.crs
        footprint = box(*src.bounds)

    zones = zones.to_crs(raster_crs)

    eligible = []
    zone_areas = {}

    for _, row in zones.iterrows():
        geometry = row.geometry

        if geometry is None or geometry.is_empty or not geometry.is_valid:
            continue

        clipped = geometry.intersection(footprint)

        if clipped.is_empty:
            continue

        area_km2 = clipped.area / 1_000_000

        if area_km2 >= MIN_ZONE_OVERLAP_KM2:
            name = str(row[ZONE_NAME_FIELD])
            eligible.append((name, clipped))
            zone_areas[name] = area_km2

    if len(zone_areas) != len(eligible):
        raise ValueError("Planning zone names must be unique")

    allocation = allocate_candidates(
        zone_areas, TARGET_CANDIDATE_COUNT
    )

    rng = np.random.default_rng(RANDOM_SEED)
    records = []

    for name, geometry in sorted(eligible):
        points = sample_points(geometry, allocation[name], rng)

        for point in points:
            records.append({
                "candidate_id": f"C{len(records) + 1:03d}",
                "zone_name": name,
                "zone_area_km2": round(zone_areas[name], 3),
                "sample_seed": RANDOM_SEED,
                "candidate_class": "unassigned",
                "geometry": point,
            })

    result = gpd.GeoDataFrame(
        records, geometry="geometry", crs=raster_crs
    )

    output_path = "outputs/exploration/distributed_candidate_points.geojson"
    result.to_crs("EPSG:4326").to_file(output_path, driver="GeoJSON")

    return result, allocation, output_path


if __name__ == "__main__":
    candidates, allocation, output_path = generate_candidate_points()

    print("Generated candidates:", len(candidates))
    print("Zone allocation:", allocation)
    print("Saved:", output_path)
