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
