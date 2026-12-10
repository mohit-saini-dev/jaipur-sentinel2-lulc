# Sentinel-2 Spectral Audit

**Source:** Sentinel-2 Level-2A
**Selected scene:** `S2A_MSIL2A_20240423T052651_R105_T43REK_20240423T113504`
**Acquisition:** 23 April 2024
**Platform:** Sentinel-2A
**MGRS tile:** 43REK
**Processing baseline:** 05.10
**Working CRS:** EPSG:32643

## 1. Source bands and native resolution

| Band | Description | Native resolution |
|---|---|---:|
| B02 | Blue | 10 m |
| B03 | Green | 10 m |
| B04 | Red | 10 m |
| B08 | Near Infrared | 10 m |
| B11 | Short-wave Infrared 1 | 20 m |
| B12 | Short-wave Infrared 2 | 20 m |
| SCL | Scene Classification Layer | 20 m |

The source assets are aligned to the same UTM grid origin. The study-area windows have matching geographic extents at their respective native resolutions.

## 2. Reflectance conversion

For the selected L2A processing baseline, the project uses the explicit conversion:

`reflectance = (DN - 1000) / 10000`

The source assets expose unit Rasterio scales and zero offsets, so this conversion is applied explicitly rather than inferred from the GeoTIFF scale metadata.

Do not clip converted reflectance to the interval [0, 1]. A small number of observations exceed 1.0 and should be retained and flagged for QA rather than silently altered.

Observed proportions above 1.0 were very small:

| Band | Valid pixels above 1.0 |
|---|---:|
| B02 | 9 of 4,400,000 |
| B03 | 13 of 4,400,000 |
| B04 | 11 of 4,400,000 |
| B08 | 10 of 4,400,000 |
| B11 | 1 of 1,100,000 |
| B12 | 4 of 1,100,000 |

## 3. Existing processing distinction

The existing FCC workflow stores raw digital numbers in B08, B04, B03 order.

The earlier NDVI preview workflow converts B04 and B08 to reflectance but clips the results to [0, 1]. It does not save a reusable NDVI raster.

The exploratory classifier uses raw FCC values for its spectral inputs and computes indices from those values. This is not a consistent reflectance feature-preparation workflow.

A new feature-preparation stage should therefore read the original Sentinel-2 assets and apply one documented conversion consistently.

## 4. Polygon-level SWIR observations

The B11 and B12 polygon summaries suggest useful spectral separation for further investigation:

- Candidate Water polygons have substantially lower SWIR medians than the other candidate classes.
- Barren candidates generally show higher SWIR medians than Vegetation and Built-up candidates.
- Some Built-up and Vegetation SWIR distributions overlap.
- The `Water_undecided` polygons show intermediate SWIR values and should not be automatically assigned to Water.

These are exploratory observations, not model-performance results or proof of label correctness.

## 5. Feature engineering direction

The proposed continuous feature set is:

- B02, B03, B04 and B08 reflectance.
- B11 and B12 reflectance.
- NDVI = (B08 - B04) / (B08 + B04).
- NDWI = (B03 - B08) / (B03 + B08).

Use a documented zero-denominator and nodata policy when calculating indices.

For a common 10 m analysis grid, resample B11 and B12 using bilinear interpolation. Their effective native spatial resolution remains 20 m; resampling does not create new spatial information.

Keep SCL separate from predictive features and resample it using nearest-neighbour interpolation.

## 6. Limitations

The spectral summaries are descriptive and depend on the current candidate polygon labels. They do not establish independent ground truth, class separability across the full study area, or classification accuracy.
