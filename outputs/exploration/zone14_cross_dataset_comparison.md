# Zone 14 Cross-Dataset Spatial Comparison

**Date:** 9 December 2026
**Status:** Exploratory comparison; no source dataset approved as authoritative

## Objective

Compare features labelled Zone 14 in the planning-zone and administrative-zone datasets. Matching labels do not establish equivalent geographic boundaries.

## Source datasets

| Dataset | Features | Zone 14 bounds (EPSG:4326) |
|---|---:|---|
| Planning zones | 17 | 75.919–76.097 E, 26.745–27.039 N |
| Current administrative zones | 24 | 75.723–75.975 E, 26.622–26.783 N |
| Administrative archive | 18 | 75.661–75.975 E, 26.583–26.783 N |

## Spatial comparison

Geometries were transformed from EPSG:4326 to EPSG:32643 before calculating intersections and unions.

| Comparison | Planning area overlapping | Other polygon overlapping | IoU |
|---|---:|---:|---:|
| Planning vs current administrative | 1.34% | 1.33% | 0.67% |
| Planning vs administrative archive | 1.21% | 0.74% | 0.46% |

IoU is intersection area divided by union area.

## Interpretation

The compared Zone 14 features have very little spatial overlap. The planning and administrative datasets therefore appear to represent different zoning systems or definitions despite sharing a zone label.

This comparison does not establish why the geometries differ, which dataset is authoritative, or whether either boundary is incorrect. The archive is not approved as a replacement for the current administrative boundary dataset.

## Decision

- Retain the comparison figure as an exploratory cross-dataset diagnostic.
- Do not interpret the result as evidence of a boundary revision or error.
- Keep the archive dataset untracked pending provenance verification.
- Do not modify training polygons or project boundaries based on this comparison alone.

## Figure

`zone14_boundary_comparison.png`
