"""Spatial grouping utilities for polygon-based validation."""

SPATIAL_GROUP_DISTANCE_M = 1000


def assign_spatial_groups(geometries, distance_m=SPATIAL_GROUP_DISTANCE_M):
    """Assign connected-component IDs using polygon edge-to-edge distance."""
    if distance_m <= 0:
        raise ValueError("distance_m must be positive")

    geometries = list(geometries)

    for geometry in geometries:
        if geometry is None or geometry.is_empty or not geometry.is_valid:
            raise ValueError("All geometries must be valid and non-empty")

    parent = list(range(len(geometries)))

    def find(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(first, second):
        root_first = find(first)
        root_second = find(second)
        if root_first != root_second:
            parent[root_second] = root_first

    for first in range(len(geometries)):
        for second in range(first + 1, len(geometries)):
            if geometries[first].distance(geometries[second]) <= distance_m:
                union(first, second)

    roots = [find(index) for index in range(len(geometries))]
    root_ids = {}
    group_ids = []

    for root in roots:
        if root not in root_ids:
            root_ids[root] = len(root_ids) + 1
        group_ids.append(root_ids[root])

    return group_ids


