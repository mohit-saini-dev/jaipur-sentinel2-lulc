# 24 November 2024 — Repeated 99-Cell SCL Neighbourhood Audit

## 1. Purpose

Investigate the repeated 99-cell Sentinel-2 Scene Classification Layer (SCL)
disagreement identified on 24 November 2024 across four overlapping granules:
REK, REL, RFK and RFL.

The objective was to determine whether the disagreement is confined to the
99-cell target footprint or continues into its surrounding neighbourhood.

This is a classification-consistency investigation. It does not establish
ground truth or authorize a training-label change.

## 2. Target and source data

- Date: 24 November 2024
- Product: Sentinel-2 Level-2A
- Layer: Scene Classification Layer (SCL)
- SCL resolution: 20 m
- CRS: EPSG:32643
- Target cells: 99 unique SCL cells per granule
- Target bounding coordinates:
  - Easting: approximately 600,170–600,570 m
  - Northing: approximately 2,999,870–2,999,990 m

### Source granule IDs

| Granule | STAC item ID | Target SCL class |
|---|---|---:|
| REK | S2B_MSIL2A_20241124T053049_R105_T43REK_20241124T075059 | 2 |
| REL | S2B_MSIL2A_20241124T053049_R105_T43REL_20241124T075059 | 5 |
| RFK | S2B_MSIL2A_20241124T053049_R105_T43RFK_20241124T075059 | 5 |
| RFL | S2B_MSIL2A_20241124T053049_R105_T43RFL_20241124T075059 | 5 |

SCL class meanings relevant to this audit:

- Class 0: NoData
- Class 2: Dark area pixels
- Class 4: Vegetation
- Class 5: Not vegetated

## 3. Input validation

The audit used the existing sample-centre records in:

`../repeated_99px_oct_nov_four_granule_scl_audit.csv`

For each granule:

- Exactly 99 sample-centre records were present.
- All 99 sample IDs were unique.
- All 99 mapped to distinct SCL row/column cells.
- No duplicate SCL cell mappings were found.
- The fetched target SCL values matched the existing audit CSV.
- The four groups represented the same physical sample-centre coordinates.

The target class distribution was:

| Granule | Class 2 | Class 5 |
|---|---:|---:|
| REK | 99 | 0 |
| REL | 0 | 99 |
| RFK | 0 | 99 |
| RFL | 0 | 99 |

## 4. Method

A separate script retrieved the SCL TIFF tiles for the four November 24 granules
from Microsoft Planetary Computer.

The TIFF reader used byte-range access and decompressed only the tiles needed
for the local neighbourhood. It used the same 5490 × 5490, 8-bit, Deflate-
compressed, 512 × 512 tiled TIFF layout checked by the existing overlap audit.

For each granule, a common-shaped local raster window was read around the
target. The window measured 11 rows × 25 columns, including a two-cell margin
around the target sample-cell bounds.

Three spatial masks were evaluated:

1. Target: the 99 unique target SCL cells.
2. 3×3 union: all unique cells within a one-cell neighbourhood of at least
   one target cell.
3. 5×5 union: all unique cells within a two-cell neighbourhood of at least
   one target cell.

The surrounding 5×5 result is the 5×5 union with the 99 target cells removed.

Overlapping neighbourhoods were combined as a union. A raster cell was
therefore counted once per region, not once for every target cell whose
neighbourhood included it.

Pixels outside a granule's raster extent were padded as value 0 (NoData).
These are unavailable pixels, not an inferred land-cover class.

## 5. Results

### 5.1 Target and neighbourhood counts

Counts below are unique SCL cells.

| Granule | Region | Total cells | NoData (0) | Dark area (2) | Vegetation (4) | Not vegetated (5) |
|---|---|---:|---:|---:|---:|---:|
| REK | Target | 99 | 0 | 99 | 0 | 0 |
| REK | 3×3 union | 162 | 21 | 99 | 1 | 41 |
| REK | 5×5 union | 231 | 49 | 99 | 1 | 82 |
| REK | Surrounding 5×5 only | 132 | 49 | 0 | 1 | 82 |
| REL | Target | 99 | 0 | 0 | 0 | 99 |
| REL | 3×3 union | 162 | 0 | 0 | 0 | 162 |
| REL | 5×5 union | 231 | 0 | 0 | 0 | 231 |
| REL | Surrounding 5×5 only | 132 | 0 | 0 | 0 | 132 |
| RFK | Target | 99 | 0 | 0 | 0 | 99 |
| RFK | 3×3 union | 162 | 21 | 0 | 1 | 140 |
| RFK | 5×5 union | 231 | 49 | 0 | 1 | 181 |
| RFK | Surrounding 5×5 only | 132 | 49 | 0 | 1 | 82 |
| RFL | Target | 99 | 0 | 0 | 0 | 99 |
| RFL | 3×3 union | 162 | 0 | 0 | 0 | 162 |
| RFL | 5×5 union | 231 | 0 | 0 | 0 | 231 |
| RFL | Surrounding 5×5 only | 132 | 0 | 0 | 0 | 132 |

### 5.2 Valid surrounding-cell percentages

NoData is excluded from the valid-cell denominator.

| Granule | Valid surrounding cells | Not vegetated | Vegetation |
|---|---:|---:|---:|
| REK | 83 | 98.795% | 1.205% |
| REL | 132 | 100.000% | 0.000% |
| RFK | 83 | 98.795% | 1.205% |
| RFL | 132 | 100.000% | 0.000% |

### 5.3 Spatial observations

- The 99-cell target footprint is aligned across all four granules.
- REK assigns class 2 to every target cell.
- REL, RFK and RFL assign class 5 to every target cell.
- Valid surrounding cells are overwhelmingly class 5 in all four granules.
- The only non-NoData class other than class 5 in the surrounding 5×5 regions
  is one class-4 cell in REK and one in RFK.
- REK and RFK each have 49 NoData cells in the 5×5 union because the target
  lies close to their raster edges.
- REL and RFL have no NoData cells in these local windows.

## 6. Interpretation

The neighbourhood audit supports describing the disagreement as a localized,
cross-granule SCL classification disagreement on 24 November 2024.

REK's class-2 assignment is unusual relative to the valid surrounding cells:
98.795% of its valid surrounding 5×5 cells are class 5. The other three
granules classify all 99 target cells as class 5, and their valid surroundings
are also overwhelmingly or entirely class 5.

This evidence suggests that the disagreement is confined to the target
footprint rather than continuing as a broad surrounding class-2 pattern.

However, agreement between three granules does not independently prove that
class 5 is the true land-cover class. The SCL outputs are classifications,
not independent ground-truth observations. No definitive land-cover label
should be assigned from this neighbourhood comparison alone.

## 7. Related spectral and visual evidence

Earlier investigation of the same 99 target sample centres found that on
24 November 2024 the mean NDVI values were:

| Granule | Mean NDVI |
|---|---:|
| REK | 0.4103 |
| REL | 0.3968 |
| RFK | 0.4219 |
| RFL | 0.4074 |

REK's mean NDVI was approximately 0.0029 above the median of the other three
granules. The earlier spectral comparison did not identify a strong unique
REK NDVI anomaly that explains its different SCL assignment.

The four-granule image comparison showed no obvious unique surface appearance
in REK over the target footprint. Visual similarity is supporting context,
not proof of the correct SCL class.

## 8. Limitations and next validation

- No independent field observations or verified reference labels were used
  to establish the true class.
- No training polygons or training labels were changed.
- NoData at granule edges limits the amount of surrounding evidence available
  in REK and RFK.
- SCL classifications from overlapping granules are not independent
  ground-truth measurements.
- The neighbourhood analysis evaluates spatial consistency, not classifier
  accuracy.

Recommended next step: if a training-label decision is needed, seek
independent reference evidence for the target footprint, such as suitable
higher-resolution imagery or verified reference data for the acquisition
period. Keep the existing label unchanged until that validation is completed.

## 9. Reproducibility and output files

This audit was generated by:

`../audit_repeated_99px_scl_neighbourhoods.py`

Outputs in this directory:

- `nov24_scl_neighbourhood_class_counts.csv`
  - Class counts and percentages by granule and neighbourhood region.
- `nov24_scl_neighbourhood_four_granule_comparison.png`
  - Four-panel SCL comparison with the target-cell union outlined in magenta
    and NoData cells hatched.

Input audit record:

`../repeated_99px_oct_nov_four_granule_scl_audit.csv`

The script and outputs are separate from the original overlap audit.

## 10. Data integrity statement

During this investigation:

- Existing overlap audit script and CSV were not modified.
- Source imagery was not modified.
- Training polygons and training labels were not modified.
- The neighbourhood audit script and its outputs were created separately.
- The percentage reporting correction was applied to the new neighbourhood
  script and its generated CSV only.
- No Git commit or push was performed as part of this audit.

---

**Status:** Neighbourhood audit completed; independent reference validation
still required before any training-label decision.
