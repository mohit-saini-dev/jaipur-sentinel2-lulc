# Zone 17 Candidate 1 — Visual Review

**Date:** 9 December 2026
**Scope:** Review of six exported exploratory images. This is visual interpretation, not land-cover validation.

## Observations

- The November candidate footprint appears connected and localized in the close-up and wider overlay.
- The eroded-core view retains fragmented pockets and narrow connections rather than one continuous interior.
- The SCL4 overlay shows partial spatial coincidence with the candidate footprint, not uniform coverage.
- The 64×64 SCL context contains clustered highlighted cells as well as gaps and isolated cells.
- The unmasked true-colour context shows a heterogeneous landscape. The imagery alone does not establish the physical identity of the candidate.

## Interpretation and limitations

The views suggest spatial continuity in the original candidate mask but sensitivity to erosion and incomplete agreement with the displayed SCL4 cells. These observations do not independently confirm or reject vegetation.

The images do not include enough legend, class-key, or provenance information to establish exact class meanings or reproduce the candidate-generation procedure. The six-point `v1_v6_candidates.geojson` contains V1–V6 point features, but its relationship to `candidate1` has not been established. Its CRS is not explicitly declared in the GeoJSON.

## Decision

Retain these images as exploratory review evidence only. Do not use them alone to modify training polygons, assign a final land-cover class, or claim classification accuracy.
