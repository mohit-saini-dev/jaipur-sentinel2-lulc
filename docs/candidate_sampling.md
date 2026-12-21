# Jaipur Distributed Training-Candidate Sampling

## Objective

Generate spatially distributed locations across Jaipur planning zones
for manual Sentinel-2 land-cover review.

These locations are review candidates, not verified training samples.

## Study area and inputs

- Planning zones: `data/study_area/jaipur_planning_zones.geojson`
- Raster footprint: `outputs/jaipur_fcc_premonsoon.tif`
- Minimum eligible zone overlap: 10 km²
- Raster CRS: EPSG:32643
- Output candidate CRS: EPSG:4326

Only planning zones with at least 10 km² of overlap with the raster
footprint are sampled.

## Sampling configuration

Configuration is maintained in `candidate_sampling_config.py`.

- Target: 250 candidate points
- Random seed: 42
- Eligible zones: determined from raster overlap
- Allocation: proportional to eligible zone area, with at least
  one candidate per eligible zone
- Candidate classes: Water, Vegetation, Built-up and Barren

The fixed seed makes sampling reproducible for unchanged inputs,
configuration and software environment.

## Outputs

### Distributed candidate points

`outputs/exploration/distributed_candidate_points.geojson`

Contains candidate IDs, planning-zone names, zone overlap areas,
sampling seed and an unassigned candidate class.

### Manual review template

`outputs/exploration/candidate_review_template.geojson`

Contains review fields:

- `review_status`: starts as `pending`
- `reviewed_class`: starts as `unassigned`
- `evidence_note`: reviewer observations
- `imagery_reference`: imagery or reference source
- `spacing_flag`: identifies candidates below the spacing threshold
- `review_priority`: indicates whether spacing needs checking

## Spatial quality control

Run the spacing validator using `candidate_spatial_validation.py`.

The current screening threshold is 100 metres. It flags candidates
whose nearest neighbour is closer than this threshold.

A spacing flag is a review prompt, not an automatic rejection.
Candidate locations are not deleted or moved by validation.

## Manual interpretation

Reviewers must inspect suitable imagery and supporting evidence
before assigning a land-cover class.

The review classes are:

1. Water
2. Vegetation
3. Built-up
4. Barren

Do not infer a class from the candidate's planning zone or from
the sampling algorithm.

Record the imagery reference and a short evidence note for each
reviewed candidate. Keep uncertain candidates unassigned until
sufficient evidence is available.

## Reproduction

From the project root with the project virtual environment active:

```bash
python -m unittest tests.test_candidate_sampling_config -v
python -m unittest tests.test_candidate_sampling -v
python candidate_sampling.py
python -m unittest tests.test_candidate_spatial_validation -v
python -m unittest tests.test_candidate_review -v
python candidate_review.py


The candidate generator writes a separate exploration output.
The review template is also separate from the existing training
GeoJSON and GeoPackage.

## Limitations

- Candidate points have not been manually interpreted.
- The 100 m spacing threshold is an initial QA setting, not a
  validated ecological or statistical sampling distance.
- Spatial distribution across planning zones does not guarantee
  representation of every land-cover class.
- Rare classes, especially water, may require targeted manual
  searches and additional candidate collection.
- The planning-zone layer is used as a spatial framework; its
  authority and currency have not been independently established.

Do not merge candidate points into training data until their
labels have been independently reviewed and verified.
