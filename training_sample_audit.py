"""Training polygon eligibility and spatial grouping audits."""

from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import geometry_mask

from spatial_grouping import (
    SPATIAL_GROUP_DISTANCE_M,
    assign_spatial_groups,
)


DEFAULT_GPKG = Path("data/training_v1.gpkg")
DEFAULT_LAYER = "training_v1"
DEFAULT_FEATURES = Path("outputs/features/sentinel2_features_10m.tif")
DEFAULT_SCL = Path("outputs/features/sentinel2_scl_10m.tif")
DEFAULT_QA = Path("outputs/features/sentinel2_qa_10m.tif")
EXCLUDED_SCL = (7,)


def count_usable_pixels(
    geometry,
    feature_data,
    scl_data,
    qa_data,
    transform,
    nodata=-9999.0,
):
    """Count pixels passing feature, QA, and SCL eligibility rules.

    SCL 7 is excluded. SCL 2 is retained for experimental inclusion.
    QA bands 1 and 2 represent source_data_valid and
    primary_analysis_valid respectively.
    """
    if geometry is None or geometry.is_empty or not geometry.is_valid:
        raise ValueError("A valid, non-empty polygon geometry is required")

    if feature_data.ndim != 3:
        raise ValueError("Feature data must have shape (bands, rows, columns)")

    if scl_data.ndim != 2:
        raise ValueError("SCL data must have shape (rows, columns)")

    if qa_data.ndim != 3 or qa_data.shape[0] < 2:
        raise ValueError("QA data must contain at least two bands")

    if feature_data.shape[1:] != scl_data.shape:
        raise ValueError("Feature and SCL raster dimensions do not match")

    if qa_data.shape[1:] != scl_data.shape:
        raise ValueError("QA and SCL raster dimensions do not match")

    mask = geometry_mask(
        [geometry],
        out_shape=scl_data.shape,
        transform=transform,
        invert=True,
        all_touched=False,
    )

    valid_features = np.all(np.isfinite(feature_data), axis=0)
    if nodata is not None:
        valid_features &= np.all(feature_data != nodata, axis=0)
    valid_qa = (qa_data[0] == 1) & (qa_data[1] == 1)
    valid_scl = ~np.isin(scl_data, EXCLUDED_SCL)

    return int(np.count_nonzero(mask & valid_features & valid_qa & valid_scl))


def audit_training_samples(
    gpkg_path=DEFAULT_GPKG,
    layer=DEFAULT_LAYER,
    feature_path=DEFAULT_FEATURES,
    scl_path=DEFAULT_SCL,
    qa_path=DEFAULT_QA,
    distance_m=SPATIAL_GROUP_DISTANCE_M,
):
    """Audit confirmed candidate polygons against feature, SCL, and QA rasters."""
    gdf = gpd.read_file(gpkg_path, layer=layer)

    required = {"poly_id", "class_id", "class_name", "status", "geometry"}
    missing = required.difference(gdf.columns)
    if missing:
        raise ValueError(f"Training layer is missing columns: {sorted(missing)}")

    if gdf.crs is None:
        raise ValueError("Training polygons must have a CRS")

    candidates = gdf[gdf["status"] == "candidate"].copy()

    with (
        rasterio.open(feature_path) as features,
        rasterio.open(scl_path) as scl,
        rasterio.open(qa_path) as qa,
    ):
        if candidates.crs != features.crs or scl.crs != features.crs:
            raise ValueError("Training polygons and rasters must share a CRS")
        if qa.crs != features.crs:
            raise ValueError("QA and feature rasters must share a CRS")

        reference = (features.width, features.height, features.transform)
        for name, raster in (("SCL", scl), ("QA", qa)):
            if (raster.width, raster.height, raster.transform) != reference:
                raise ValueError(f"{name} and feature rasters must share the same grid")

        if qa.count < 2:
            raise ValueError("QA raster must contain source and analysis validity bands")

        feature_data = features.read()
        scl_data = scl.read(1)
        qa_data = qa.read()

        candidates["usable_pixels"] = [
            count_usable_pixels(
                geometry,
                feature_data,
                scl_data,
                qa_data,
                features.transform,
                features.nodata,
            )
            for geometry in candidates.geometry
        ]

    candidates = candidates.reset_index(drop=True)
    candidates["spatial_group"] = None

    contributing = candidates["usable_pixels"] > 0
    candidates.loc[contributing, "spatial_group"] = assign_spatial_groups(
        candidates.loc[contributing].geometry,
        distance_m,
    )
    candidates["spatial_group"] = candidates["spatial_group"].astype("Int64")

    return candidates
