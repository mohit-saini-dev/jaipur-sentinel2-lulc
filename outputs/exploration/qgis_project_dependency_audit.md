# QGIS Project Dependency Audit

**Updated:** 9 December 2026
**Project:** `jaipur_lulc.qgz`

## Dependency verification

The QGIS project uses relative paths for all six local data dependencies:

| Layer | Provider | Configured source | Result |
|---|---|---|---|
| Esri Satellite | WMS | ArcGIS World Imagery XYZ URL | URL-based layer |
| jaipur_administrative_zones | OGR | `./data/study_area/jaipur_administrative_zones.geojson` | Found |
| jaipur_fcc_premonsoon | GDAL | `./outputs/jaipur_fcc_premonsoon.tif` | Found |
| jaipur_lulc_2026 | GDAL | `./outputs/jaipur_lulc_2026.tif` | Found |
| jaipur_training | OGR | `./data/jaipur_training.geojson` | Found |
| training_v1 | OGR | `./data/training_v1.gpkg` | Found |
| v1_v6_candidates | OGR | `./outputs/exploration/v1_v6_candidates.geojson` | Found |

All six local files were confirmed present on 9 December 2026. The Esri imagery basemap is a network URL, not a local dependency.

## Portability and visual validation

- The LULC raster source is now relative (`./outputs/jaipur_lulc_2026.tif`), replacing the previously documented machine-specific absolute path.
- All inspected local data sources use relative paths.
- QGIS project portability repair and visual validation have been completed.
- The earlier unresolved portability and visual-validation follow-ups are closed.

## Scope and limitations

This audit records configured paths, file existence, and the completed QGIS visual validation. It does not establish classification accuracy or ground-truth validity of the LULC raster.
