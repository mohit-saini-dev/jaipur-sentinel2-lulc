def classify_geometry_against_footprint(geometry, footprint):
    """
    Classify a geometry's spatial relationship to a raster footprint.

    Both geometries must use the same coordinate reference system.

    Returns:
        "inside", "partial_overlap", or "outside"

    Raises:
        ValueError: If either geometry is missing, empty, or invalid.
    """
    if geometry is None or footprint is None:
        raise ValueError("Geometry and footprint are required")

    if geometry.is_empty or footprint.is_empty:
        raise ValueError("Geometry and footprint must not be empty")

    if not geometry.is_valid or not footprint.is_valid:
        raise ValueError("Geometry and footprint must be valid")

    if footprint.covers(geometry):
        return "inside"

    if footprint.intersects(geometry):
        return "partial_overlap"

    return "outside"


def clip_geometry_to_footprint(geometry, footprint):
    """
    Return the portion of a geometry inside a raster footprint.

    Both geometries must use the same coordinate reference system.

    Returns:
        A clipped geometry, or None when there is no intersection.

    Raises:
        ValueError: If either geometry is missing, empty, or invalid.
    """
    status = classify_geometry_against_footprint(geometry, footprint)

    if status == "outside":
        return None

    if status == "inside":
        return geometry

    clipped = geometry.intersection(footprint)

    if clipped.is_empty:
        return None

    return clipped


def summarize_geometry_eligibility(geometries, footprint):
    """
    Count geometries by their spatial relationship to a raster footprint.

    Every geometry is validated using classify_geometry_against_footprint.

    Returns:
        Dictionary containing counts for inside, partial_overlap, and outside.

    Raises:
        ValueError: If the footprint or any geometry is missing,
                    empty, or invalid.
    """
    summary = {
        "inside": 0,
        "partial_overlap": 0,
        "outside": 0,
    }

    for geometry in geometries:
        status = classify_geometry_against_footprint(
            geometry, footprint
        )
        summary[status] += 1

    return summary
