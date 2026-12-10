# Spatial Validation Strategy

## Status

Provisional development-validation design for the current 41 candidate
training polygons. This is a methodology record, not evidence of validated
model performance or independent ground-truth accuracy.

## Candidate training set

The current candidate set contains 41 polygons across four classes:

- Barren: 12 polygons
- Built-up: 14 polygons
- Vegetation: 12 polygons
- Water: 3 polygons

The 15 `pending_candidate` polygons (`Hill_undecided` and
`Water_undecided`) are excluded until their labels are reviewed.

## Why pixel-level random splitting is unsuitable

The earlier exploratory classifier sampled pixels from only four polygons
and used a random pixel-level train/test split. Pixels from the same polygon
could therefore occur in both sets. Because nearby pixels share spectral
and spatial characteristics, this can produce optimistic evaluation through
spatial leakage.

That earlier experiment (Random Forest, 150 trees, maximum depth 16,
random state 42) is a prototype, not a reliable estimate of generalisation.

## Group construction

Polygon proximity was examined using geometry edge-to-edge distances.
Connected components were evaluated at 250 m, 500 m, 1,000 m and 2,000 m.

| Distance threshold | Groups | Singleton groups | Largest group |
|---|---:|---:|---:|
| 250 m | 34 | 28 | 3 |
| 500 m | 32 | 24 | 3 |
| 1,000 m | 22 | 13 | 7 |
| 2,000 m | 9 | 1 | 15 |

At 1,000 m, the resulting 22 groups provide a practical compromise between
keeping nearby polygons together and retaining enough groups for
cross-validation. This threshold is pragmatic; it is not an empirically
estimated spatial-autocorrelation range.

Connected components are transitive: two polygons can belong to the same
group even when their direct separation exceeds the threshold, if a chain
of nearby polygons connects them.

## Site-ID caution

Built-up polygons contain 14 polygons across 11 site IDs. Two site IDs each
associate two polygons:

- `BLT_centralA`: BLT001 and BLT006, approximately 3,787.6 m apart.
- `BLT_centralB`: BLT002 and BLT007, approximately 1,344.9 m apart.

Grouping every polygon with the same site ID, regardless of distance, can
create geographically disconnected groups and undesirable fold imbalance.
Geometry-only grouping at 1,000 m and geometry grouping supplemented by
local same-site links within 1,000 m produced the same groups and folds in
the reviewed analysis.

## Provisional cross-validation

The reviewed configuration is:

`StratifiedGroupKFold(n_splits=3, shuffle=True, random_state=42)`

Using 1,000 m geometry-connected groups:

| Fold | Training polygons | Validation polygons | Validation class counts |
|---|---:|---:|---|
| 1 | 27 | 14 | Barren 4, Built-up 5, Vegetation 4, Water 1 |
| 2 | 27 | 14 | Barren 4, Built-up 5, Vegetation 4, Water 1 |
| 3 | 28 | 13 | Barren 4, Built-up 4, Vegetation 4, Water 1 |

All four classes occur in every validation fold. However, each fold contains
only one Water polygon. Water-class metrics will consequently be highly
uncertain and should not be interpreted as robust evidence of class-level
generalisation.

## Recommended evaluation safeguards

1. Keep all pixels from a polygon in the same fold.
2. Use the fixed polygon group assignments for all model comparisons.
3. Fit preprocessing steps using training data only within each fold.
4. Report per-class precision, recall and F1 alongside macro and weighted
   summaries; show the underlying support counts.
5. Record fold-level results and variability rather than relying on a
   single aggregate score.
6. Treat Water results cautiously because the candidate set contains only
   three polygons.
7. Do not tune the grouping threshold to maximise model scores.
8. Keep pending polygons out of training and validation until their labels
   have been reviewed.

## Limitations and next steps

The 1,000 m grouping threshold is a provisional spatial separation rule.
It does not establish statistical independence, and the connected groups
may span larger distances due to transitive links.

This is internal spatial development validation based on manually reviewed
candidate polygons. It is not independent ground-truth validation. More
representative reference labels, especially for Water, are needed before
making defensible accuracy claims.

Before model evaluation, preserve the group-to-fold assignments and verify
that no polygon or spatial group is shared between training and validation
within a fold.
