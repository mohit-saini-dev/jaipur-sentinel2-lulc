"""Spatial distribution and nearest-neighbour checks for candidate points."""

import numpy as np


def validate_candidate_spacing(candidates, min_separation_m=100.0):
    """
    Measure nearest-neighbour distances in metres.

    Candidates are reprojected to their metric CRS before measurement.
    The function reports close candidates but never changes their locations.
    """
    if min_separation_m <= 0:
        raise ValueError("Minimum separation must be positive")

    if candidates.crs is None:
        raise ValueError("Candidate points must have a CRS")

    if candidates.empty:
        raise ValueError("Candidate dataset is empty")

    if candidates.geometry.isna().any():
        raise ValueError("Candidate dataset contains missing geometries")

    if not candidates.geom_type.eq("Point").all():
        raise ValueError("All candidate geometries must be Points")

    if not candidates.geometry.is_valid.all():
        raise ValueError("Candidate dataset contains invalid geometries")

    metric = candidates.to_crs("EPSG:32643")
    coordinates = np.column_stack(
        (metric.geometry.x.to_numpy(), metric.geometry.y.to_numpy())
    )

    if len(coordinates) < 2:
        return {
            "candidate_count": len(coordinates),
            "minimum_distance_m": None,
            "median_nearest_distance_m": None,
            "maximum_nearest_distance_m": None,
            "flagged_count": 0,
            "flagged_candidate_ids": [],
            "nearest_neighbor_distances_m": [],
            "threshold_m": float(min_separation_m),
        }

    differences = coordinates[:, None, :] - coordinates[None, :, :]
    distances = np.sqrt(np.sum(differences ** 2, axis=2))
    np.fill_diagonal(distances, np.inf)

    nearest = distances.min(axis=1)
    flagged_indices = np.flatnonzero(nearest < min_separation_m)

    if "candidate_id" in candidates.columns:
        candidate_ids = candidates["candidate_id"].astype(str).tolist()
    else:
        candidate_ids = candidates.index.astype(str).tolist()

    return {
        "candidate_count": len(coordinates),
        "minimum_distance_m": float(nearest.min()),
        "median_nearest_distance_m": float(np.median(nearest)),
        "maximum_nearest_distance_m": float(nearest.max()),
        "flagged_count": len(flagged_indices),
        "flagged_candidate_ids": [
            candidate_ids[index] for index in flagged_indices
        ],
        "nearest_neighbor_distances_m": nearest.tolist(),
        "threshold_m": float(min_separation_m),
    }
