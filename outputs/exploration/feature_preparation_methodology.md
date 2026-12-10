# Sentinel-2 Feature Preparation Methodology

## Status

This document specifies the proposed feature-preparation workflow for the
Jaipur LULC project. It is a methodology specification, not evidence that
the feature stack or classifier inputs have already been generated.

## Selected scene

Selected Sentinel-2 Level-2A scene:

`S2A_MSIL2A_20240423T052651_R105_T43REK_20240423T113504`

- Platform: Sentinel-2A
- Tile: 43REK
- Acquisition: 2024-04-23 05:26:51 UTC
- Tile-level cloud-cover metadata: 0.000017%
- Processing baseline: 05.10

The cloud-cover value is tile-level metadata and should not be interpreted
as a measured cloud percentage over the Jaipur study area.

## Study grid and source assets

The study area is represented by a 20 km × 22 km grid in EPSG:32643.

| Asset | Native resolution | Data type | NoData |
|---|---:|---|---:|
| B02 (Blue) | 10 m | uint16 | 0 |
| B03 (Green) | 10 m | uint16 | 0 |
| B04 (Red) | 10 m | uint16 | 0 |
| B08 (NIR) | 10 m | uint16 | 0 |
| B11 (SWIR 1) | 20 m | uint16 | 0 |
| B12 (SWIR 2) | 20 m | uint16 | 0 |
| SCL | 20 m | uint8 | 0 |

The source assets share the same projected origin and compatible extents
at their native resolutions. The 10 m study grid is 2,200 × 2,000 pixels;
the corresponding 20 m grid is 1,100 × 1,000 pixels. The reviewed windows
are aligned, so reprojection is not required for this scene and grid.

## Reflectance conversion

Rasterio reports scale 1 and offset 0 for the inspected assets. Therefore,
apply the Sentinel-2 L2A quantification conversion explicitly:

`reflectance = (DN - 1000) / 10000`

Do not assume Rasterio automatically applies this conversion.

Do not silently clip reflectance values to the interval [0, 1]. The spectral
audit found a small number of source values above 1.0:

| Band | Values above 1.0 | Valid source pixels examined |
|---|---:|---:|
| B02 | 9 | 4,400,000 |
| B03 | 13 | 4,400,000 |
| B04 | 11 | 4,400,000 |
| B08 | 10 | 4,400,000 |
| B11 | 1 | 1,100,000 |
| B12 | 4 | 1,100,000 |

Preserve these values in the initial feature preparation and flag them for
quality review. Any later exclusion or correction must be explicit and
documented rather than silently clipping the data.

## Proposed feature stack

The proposed continuous feature stack contains:

- B02, B03, B04 and B08 reflectance
- B11 and B12 reflectance
- NDVI: `(B08 - B04) / (B08 + B04)`
- NDWI: `(B03 - B08) / (B03 + B08)`

Use float32 for continuous feature outputs. Handle zero denominators and
NoData explicitly; do not allow invalid divisions to become untracked
infinite or misleading values.

The output grid is 10 m in EPSG:32643. Resample continuous B11 and B12
from their native 20 m grids to the 10 m grid using bilinear interpolation.
This does not create new 10 m spatial information: the effective native
resolution of those SWIR measurements remains 20 m.

## Scene Classification Layer (SCL)

Keep SCL as a separate quality-assurance layer, not as a predictive
spectral feature or a substitute for reference labels.

When aligning SCL to the 10 m grid, use nearest-neighbour resampling because
SCL values are categorical.

The proposed QA policy is:

- Exclude classes 0 (NoData), 1 (saturated or defective), 3 (cloud shadow),
  8 (medium-probability cloud), 9 (high-probability cloud), 10 (cirrus) and
  11 (snow or ice) from the primary clear-pixel feature mask.
- Retain class 2 (dark area pixels) as a separately flagged category for
  review and sensitivity checks rather than automatically discarding it.
- Retain class 7 (unclassified) as a separately flagged category; inspect
  its distribution before deciding how it affects analysis.
- Preserve the original SCL values in the QA output so masking decisions
  remain auditable.

The final mask policy should be recorded alongside any feature extraction
or model run. Polygon labels and SCL categories must remain conceptually
separate.

## Reproducibility and implementation notes

The existing acquisition and FCC scripts independently perform scene
selection and define study bounds. A future feature-preparation script
should use the exact selected scene identifier above and the same documented
study grid, rather than silently selecting a different scene.

Read the original STAC band assets for feature preparation. Do not derive
the analytical feature stack from the display-oriented FCC raster.

The proposed implementation can use the existing Rasterio and NumPy
environment; no additional dependency is specified by this methodology.

The repository ignores `*.tif` outputs by default. Any decision to version
large raster products should be made deliberately, with storage and
reproducibility considerations documented.

## Outstanding implementation and validation

The following remain to be implemented or verified:

1. A deterministic feature-preparation script.
2. Explicit reflectance conversion and NoData handling.
3. Continuous-band resampling and categorical SCL alignment.
4. NDVI and NDWI generation with safe denominator handling.
5. Feature-stack grid, transform, dtype and mask validation.
6. Pixel extraction for reviewed candidate polygons.
7. Fold-aware preprocessing and spatial cross-validation.

Until these steps are completed and audited, this document describes the
intended methodology only. It does not establish model accuracy or a final
land-cover classification.
