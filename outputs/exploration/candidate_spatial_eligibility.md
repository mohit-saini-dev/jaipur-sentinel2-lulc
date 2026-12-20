# Candidate Spatial Eligibility Review

**Review date:** 20 December 2026

## 1. Purpose

This report records the spatial eligibility of exploratory candidate
datasets relative to the current Jaipur Sentinel-2 raster footprint.

Spatial intersection is only a geographic screening criterion. It does
not establish land-cover identity, label correctness, or training
suitability.

## 2. Reference footprint

The current raster footprint is:

- CRS: EPSG:32643
- Bounds: 571500, 2966500, 591500, 2988500
- Dimensions: 2000 × 2200 pixels
- Pixel size: 10 m

The corresponding study-area GeoJSON is
`data/study_area/jaipur_study_area.geojson`.

This is the rectangular raster footprint, not an official Jaipur
municipal boundary.

## 3. Candidate assessments

### Administrative Zone 17

Source: `data/study_area/jaipur_administrative_zones.geojson`

- Zone 17 intersects the raster footprint but is not fully contained.
- Its centroid lies outside the raster footprint.
- Only the clipped intersection can be considered for further review.
- The zone boundary does not establish a land-cover class.

**Decision:** Partial spatial eligibility only. Do not use the complete
zone as a training polygon or assign it a vegetation label.

### November dark/not-vegetated clusters

Source: `outputs/exploration/nov24_dark_notveg_clusters.geojson`

- 67 polygon features were assessed.
- All 67 lie outside the current raster footprint.
- None intersects the current raster footprint.

**Decision:** Exclude these geometries from the current study area.
Their exclusion is spatial, not a statement about their land-cover class.

### V1–V6 candidate points

Source: `outputs/exploration/v1_v6_candidates.geojson`

- The file contains six point features.
- The GeoJSON does not declare a CRS.
- The points are spatially clustered rather than distributed across
  the study area.
- Their relationship to the Zone 17 visual candidate has not been
  established.

**Decision:** Hold these points from training use. Establish their CRS,
coordinate provenance, and candidate-generation relationship before
performing a definitive spatial overlay or assigning labels.

## 4. Visual review limitation

The existing Zone 17 visual review is documented in
`zone17_candidate1_visual_review.md`.

That review describes exploratory imagery and SCL agreement, but does
not independently establish the physical identity of the candidate.
It must not be treated as ground truth or classification validation.

## 5. Training-data decision

No candidate in this review is approved as a new labelled training
polygon.

Before training use, a candidate requires:

1. Verified CRS and coordinate provenance.
2. Spatial intersection with the reference raster footprint.
3. Inspection of the clipped geometry where partial overlap occurs.
4. Independent land-cover evidence for its proposed label.
5. Review of geometry validity and spatial distribution.

These checks are separate from model validation and do not replace
spatially independent train/test splitting.

## 6. Scope

This report records screening decisions only. It does not modify
existing training polygons, raster outputs, candidate geometries,
or classifier configuration.
