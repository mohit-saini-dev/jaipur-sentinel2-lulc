# Training Label and Sentinel-2 SCL Review

**Review status:** Exploratory review completed
**Training dataset:** `data/training_v1.gpkg`
**SCL source:** Selected Sentinel-2 L2A scene, 23 April 2024

## 1. Label status

The 56 training polygons contain:

- 41 candidate polygons across Barren, Built-up, Vegetation and Water.
- 12 pending `Hill_undecided` polygons.
- 3 pending `Water_undecided` polygons.

Pending labels are not confirmed ground truth and must not be silently converted into model classes.

## 2. SCL interpretation

The Scene Classification Layer is a quality and contextual layer, not independent ground-truth land-cover data.

Within the study area, the sampled SCL composition was:

| SCL class | Pixels | Approx. share |
|---|---:|---:|
| 2 — Dark area | 209 | 0.02% |
| 4 — Vegetation | 31,866 | 2.90% |
| 5 — Not vegetated | 1,064,536 | 96.78% |
| 6 — Water | 2,587 | 0.24% |
| 7 — Unclassified | 802 | 0.07% |

SCL classes 4, 5 and 6 are broad contextual categories. They cannot independently establish the detailed training labels, particularly the distinction between Built-up and Barren.

## 3. Polygon-level observations

- Vegetation candidates contain varying mixtures of SCL classes 4 and 5.
- Most Built-up and Barren candidates are predominantly class 5.
- `WAT001` is entirely SCL class 7.
- `WAT002` is approximately 99.3% class 6.
- `WAT003` contains a mixture of classes 2, 5 and 6.
- All three `Water_undecided` polygons are predominantly or entirely SCL class 4.
- The `Hill_undecided` polygons are almost entirely class 5.

These observations identify polygons for further review; they do not automatically prove or disprove their labels.

## 4. QA handling decision

Keep SCL separate from predictive spectral features.

Flag questionable SCL observations for review rather than treating SCL classes as training labels. In particular:

- Preserve class 7 as identifiable; do not automatically discard it.
- Retain class 2 as a separately identifiable dark-area category for sensitivity review.
- Exclude true invalid, defective, cloud, cloud-shadow and snow classes from the primary valid-observation mask.
- Document any later masking or sensitivity analysis explicitly.

## 5. Limitation

SCL agreement is supporting contextual evidence only. Final label resolution requires independent visual, spatial or reference-data review.
