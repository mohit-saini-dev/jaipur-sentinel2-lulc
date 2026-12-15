from shapely import make_valid


def prepare_polygon_geometry(geom):
    """Return a valid polygonal geometry, or None if it cannot be used."""
    if geom is None or geom.is_empty:
        return None

    if geom.geom_type not in ("Polygon", "MultiPolygon"):
        return None

    if not geom.is_valid:
        geom = make_valid(geom)

    if (
        geom.is_empty
        or not geom.is_valid
        or geom.geom_type not in ("Polygon", "MultiPolygon")
    ):
        return None

    return geom
