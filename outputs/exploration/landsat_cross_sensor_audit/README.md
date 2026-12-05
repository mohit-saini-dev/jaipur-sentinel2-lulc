# Landsat Cross-Sensor Audit of Sentinel-2 SCL Disagreement Footprints

## Purpose

This audit uses an independent Landsat 8 Collection 2 Level-2 observation
to examine two localized footprints associated with repeated Sentinel-2
Scene Classification Layer (SCL) disagreement on 24 November 2024.

The analysis asks whether the disagreement footprints exhibit unusual
spectral brightness relative to their immediate surroundings. It does not
treat Landsat classification or reflectance as ground truth.

## Source scene

- Scene: LC08_L2SP_147041_20241126_20241202_02_T1
- Acquisition date: 26 November 2024
- Sensor: Landsat 8 OLI/TIRS
- Product: Collection 2 Level-2
- CRS: EPSG:32643
- Pixel size: 30 m
- Surface-reflectance bands: SR_B2 through SR_B7
- Reflectance scaling: DN * 0.0000275 - 0.2
- Valid DN range used: 7273–43636

## Target footprints and sampling

Two unique projected geometries were analysed:

| Footprint | Geometry area | Target pixels | Ring pixels |
|---|---:|---:|---:|
| 99px | 3.96 ha | 39 | 124 |
| 126px | 5.04 ha | 61 | 173 |

The three GeoJSON records associated with the 99px disagreement are
identical projected geometries and were deduplicated. They are one
footprint, not three independent samples.

Each comparison ring is a 90 m buffer around the target, with the target
geometry removed. Pixels are selected by pixel-centre inclusion
(`all_touched=False`).

Landsat 30 m pixels are substantially coarser than Sentinel-2 10 m pixels.
Pixel counts between the two sensors are therefore not directly comparable.

## QA handling

The script reports QA_PIXEL, QA_RADSAT and SR_QA_AEROSOL summaries.

Two spectral-statistics sets are retained:
- `all_valid`: pixels satisfying the valid surface-reflectance DN range.
- `qa_screened`: additionally excludes QA_PIXEL bits 0–5 (fill, dilated
  cloud, cirrus, cloud, cloud shadow and snow).

The QA-screened results are a sensitivity check, not a guarantee of
atmospheric or surface-reflectance accuracy.

No target or ring pixels in this audit were flagged for SR band saturation
or terrain occlusion.

Aerosol quality is a major limitation:
- 99px target: 39/39 pixels flagged high aerosol.
- 126px target: 61/61 pixels flagged high aerosol.
- Most ring pixels were also flagged high aerosol.
- Most pixels were marked as having interpolated aerosol.

Consequently, the reflectance comparison must be interpreted cautiously.
Filtering high-aerosol target pixels would leave no target sample in either
footprint.

## QA-screened spectral means

| Metric | 99px target | 99px ring | 126px target | 126px ring |
|---|---:|---:|---:|---:|
| SR_B2 | 0.018623 | 0.039884 | 0.025328 | 0.043003 |
| SR_B3 | 0.045232 | 0.076538 | 0.055656 | 0.081949 |
| SR_B4 | 0.044896 | 0.090302 | 0.063344 | 0.103286 |
| SR_B5 | 0.118238 | 0.227612 | 0.120184 | 0.205831 |
| SR_B6 | 0.071276 | 0.199472 | 0.095283 | 0.208700 |
| SR_B7 | 0.041839 | 0.129511 | 0.061151 | 0.146195 |
| NDVI | 0.441947 | 0.445312 | 0.305996 | 0.335028 |

## Findings

1. Both target footprints have lower mean reflectance than their respective
   90 m rings across all six analysed surface-reflectance bands.

2. The 99px footprint has nearly identical NDVI to its ring (approximately
   0.442 versus 0.445), despite lower reflectance across all bands. This is
   consistent with a brightness or illumination difference, but does not
   identify its cause.

3. The 126px footprint also has lower reflectance across all six bands,
   while its NDVI is somewhat lower than its ring (approximately 0.306
   versus 0.335). Its spectral behaviour is not identical to the 99px
   footprint.

4. Removing QA_PIXEL-flagged pixels has little effect on the spectral
   means. The brightness contrast is therefore not explained by the small
   number of cloud-flagged pixels.

5. High aerosol flags across all target pixels substantially limit
   confidence in interpreting the surface-reflectance values.

## Interpretation and limitations

The Landsat observation supports the presence of localized lower
brightness in both disagreement footprints relative to their immediate
surroundings. The 99px footprint's similar NDVI and lower reflectance
across bands are compatible with an illumination-related brightness
difference.

However, this single Landsat observation does not establish terrain shadow
as the cause of the Sentinel-2 SCL disagreement. The local ring is not a
matched land-cover control, the sensors have different spatial resolutions,
and aerosol quality is poor.

NDVI and band statistics are descriptive evidence, not ground truth.
No land-cover label should be changed solely on the basis of this audit.

## Next investigation

Compare the target footprints with local DEM-derived slope, aspect and
hillshade under the November acquisition sun geometry. Treat terrain
illumination as a hypothesis to test, not a confirmed explanation.

## Outputs

- `spectral_statistics.csv`: band and NDVI summary statistics for original
  and QA-screened pixel sets.
- `qa_summary.csv`: QA_PIXEL, QA_RADSAT and SR_QA_AEROSOL summaries.
- `footprint_and_pixel_counts.csv`: target and ring pixel counts and
  footprint metadata.
- `run_metadata.json`: scene, scaling, sampling and limitation metadata.

The audit script is located at
`outputs/exploration/audit_landsat_target_cross_sensor.py`.

Raw Landsat archives and extracted rasters are local source data and are
intentionally excluded from version control.
