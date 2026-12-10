# Training Data Quality Audit

**Audit status:** Read-only audit completed
**Dataset:** `data/training_v1.gpkg`
**Working CRS:** EPSG:32643

## 1. Dataset inventory

The GeoPackage contains 56 polygon features:

| Class | Polygons | Status |
|---|---:|---|
| Barren | 12 | Candidate |
| Built-up | 14 | Candidate |
| Vegetation | 12 | Candidate |
| Water | 3 | Candidate |
| Hill_undecided | 12 | Pending candidate |
| Water_undecided | 3 | Pending candidate |
| **Total** | **56** | |

Only the 41 polygons marked `candidate` represent the current four-class candidate training set. The 15 pending polygons are not confirmed training labels and must remain excluded unless separately reviewed and resolved.

## 2. Geometry integrity

The audit found:

- 56 Polygon geometries.
- No missing or empty geometries.
- No invalid geometries.
- No duplicate or missing `poly_id` values.
- No intersecting polygon pairs, positive-area overlaps, boundary-only touches, or exact duplicate geometries.

These checks establish geometric consistency, not thematic correctness of the labels.

## 3. Raster alignment and polygon sampling

The FCC and current working LULC rasters share:

- CRS: EPSG:32643
- Dimensions: 2,200 rows × 2,000 columns
- Pixel size: 10 m
- Bounds: 571500, 2966500, 591500, 2988500
- Matching affine transforms
- Nodata value: 0

The training GeoPackage uses the same CRS. All 56 polygons contain at least one pixel centre under the centre-based sampling check.

Across the polygons, 163,610 pixel centres were counted:

| Class / status | Pixel centres |
|---|---:|
| Barren — candidate | 19,038 |
| Built-up — candidate | 68,785 |
| Vegetation — candidate | 24,794 |
| Water — candidate | 8,764 |
| Hill_undecided — pending | 40,562 |
| Water_undecided — pending | 1,667 |
| **Total** | **163,610** |

All these pixels were reported as raster-valid by the Rasterio mask check. Raster validity does not establish that reflectance values or polygon labels are correct. Pixel counts are not independent training-sample counts.

## 4. Spatial validation considerations

The 41 candidate polygons comprise four classes. Spatial grouping was evaluated to reduce leakage between nearby polygons.

A provisional geometry-based grouping method connects polygons whose edges are within 1,000 m and keeps connected components together during three-fold StratifiedGroupKFold validation.

This produced 22 spatial groups. All three folds contained all four classes. However, each validation fold contained only one Water polygon.

Important limitations:

- The 1,000 m distance is a pragmatic grouping threshold, not a measured spatial autocorrelation range.
- Connected components can span distances greater than the direct threshold through transitive links.
- The folds provide internal spatial development validation, not independent ground-truth validation.
- Three Water polygons are insufficient for robust class-specific Water performance estimates.

## 5. Current interpretation and next steps

The candidate dataset is geometrically valid and aligned with the working raster grid. This does not mean all candidate labels are confirmed.

Before model evaluation:

1. Keep the 15 pending polygons out of the confirmed training set.
2. Review uncertain water and hill labels using independent evidence.
3. Prepare consistent Sentinel-2 reflectance features.
4. Extract samples with reproducible polygon-level provenance.
5. Keep spatial groups intact during model development and validation.
6. Obtain independent reference labels before making final accuracy claims.

No classification accuracy or independent validation claim is established by this audit.
