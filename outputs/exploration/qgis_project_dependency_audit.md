# QGIS Project Dependency Audit

**Date:** 8 December 2026
**Project:** `jaipur_lulc.qgz`

## Objective

Inspect the QGIS project archive and verify its configured layer
providers and local data dependencies.

## Layer audit

| Layer | Provider | Source type | Result |
|---|---|---|---|
| Esri Satellite | WMS | XYZ web tile URL | URL-based layer |
| jaipur_administrative_zones | OGR | Relative GeoJSON | Found |
| jaipur_fcc_premonsoon | GDAL | Relative GeoTIFF | Found |
| jaipur_lulc_2026 | GDAL | Absolute GeoTIFF | Found |
| jaipur_training | OGR | Relative GeoJSON | Found |
| training_v1 | OGR | Relative GeoPackage | Found |
| v1_v6_candidates | OGR | Relative GeoJSON | Found |

## Findings

- Six local data dependencies were found at their configured paths.
- The Esri Satellite layer uses a WMS provider and an XYZ tile URL.
  It must not be treated as a local filesystem dependency.
- The LULC raster exists at:
  `/mnt/c/Users/Dell/jaipur-sentinel2-lulc/outputs/jaipur_lulc_2026.tif`
- The raster is approximately 0.7 MB.
- The LULC raster uses an absolute machine-specific path, unlike the
  other local data sources, which use relative paths.
- The project XML has an empty `homePath` attribute.

## Assessment

The inspected local dependencies are present on the current machine.
The absolute LULC raster path is a portability concern.

This audit verifies configured paths and provider metadata; it does
not establish that every layer renders correctly inside QGIS.

## Recommended follow-up

- Replace the absolute LULC raster path with a suitable relative path.
- Open the project in QGIS and visually verify all layers.
- Save and reopen the project to confirm that paths persist correctly.

## Decision

Do not modify or commit the QGIS project as part of this audit.
Keep the project dependency findings documented separately until
the portability repair and QGIS visual validation are complete.
