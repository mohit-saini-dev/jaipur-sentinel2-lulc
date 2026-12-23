# Training Sample Eligibility and Spatial Grouping Audit

## Purpose

This audit evaluates usable pixels in candidate Sentinel-2 training polygons
and assigns spatial groups for cautious internal development checks.

It is not a classification accuracy assessment or independent ground-truth
validation.

## Inputs

- Training polygons: `data/training_v1.gpkg`, layer `training_v1`.
- Feature stack: `outputs/features/sentinel2_features_10m.tif`.
- Scene Classification Layer: `outputs/features/sentinel2_scl_10m.tif`.
- Quality flags: `outputs/features/sentinel2_qa_10m.tif`.

All rasters must share the same CRS, dimensions and affine transform.
Training polygons must use the raster CRS.

## Pixel eligibility

Only polygons with `status=candidate` are evaluated. A pixel is eligible
when:

1. Every feature band contains a finite value.
2. No feature band contains its declared nodata value.
3. QA band 1 (`source_data_valid`) equals 1.
4. QA band 2 (`primary_analysis_valid`) equals 1.
5. SCL class 7 is absent.

Pixel inclusion uses pixel centres (`all_touched=False`). SCL class 2 is
retained experimentally; this does not independently verify its label.

Zero-pixel polygons remain in the output and are not silently deleted or
relabelled.

## Spatial grouping

Contributing polygons are assigned connected-component groups when their
edge-to-edge distance is at most 1,000 metres. Group membership is
transitive, so a component's overall diameter can exceed 1,000 metres.

The threshold is provisional, not an empirically estimated spatial
autocorrelation range.

## Current results

- Candidate polygons: **41**
- Contributing polygons: **40**
- Zero-pixel polygons: **1**
- Eligible pixels: **120,030**
- Spatial groups: **23**

Water occurs in only two contributing groups, each represented by one
polygon. The current sample does not support robust four-class grouped
cross-validation.

`WAT001` remains labelled Water in the source dataset but contributes zero
pixels because all its pixels are SCL class 7. Its label and geometry
have not been changed.

## Reproduction

From the repository root with the project environment active:

```bash
python scripts/audit_training_samples.py
pytest -q
```

## Limitations

- This audit does not establish independent ground truth.
- SCL class 2 retention is experimental.
- The grouping threshold is provisional.
- Grouping does not establish statistical independence.
- Available water representation is insufficient for robust four-class
  grouped cross-validation.
- No classification accuracy estimate should be inferred.
