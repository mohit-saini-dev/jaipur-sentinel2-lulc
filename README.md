# Jaipur Sentinel-2 Land Use / Land Cover (LULC)

An ongoing geospatial remote-sensing project investigating land-use and
land-cover mapping across Jaipur, Rajasthan, India, using Sentinel-2
multispectral imagery.

**Project status:** Exploratory analysis and validation in progress.
The current classification output is a working product, not a
ground-truth-validated final map. No classification accuracy claim is made.

## Visual Outputs

### LULC Classification Preview

![Jaipur LULC Classification Preview](outputs/jaipur_lulc_preview.png)

*Current working classification visualisation. Exploratory output, not a ground-truth-validated final map.*

### NDVI Preview

![Jaipur NDVI Preview](outputs/ndvi_preview.png)

*Spatial visualisation of the Normalised Difference Vegetation Index (NDVI).*

## Study Area and Data

- **Area:** Jaipur, Rajasthan, India
- **Working CRS:** EPSG:32643 (WGS 84 / UTM zone 43N)
- **Satellite data:** Sentinel-2 Level-2A
- **Data access:** Microsoft Planetary Computer STAC catalogue
- **Spectral inputs explored:** Blue, Green, Red and Near-Infrared bands,
  with derived spectral indices where applicable.

The repository includes administrative and planning-zone boundaries,
training geometries, and a GeoPackage used during training-data evaluation.

## Project Components

### Image processing

- `01_stream_jaipur.py` — searches Sentinel-2 imagery and streams
  selected bands for the Jaipur study area.
- `02_stream_fcc.py` — creates a georeferenced false-colour composite.
- `03_train_classifier.py` — experimental Random Forest workflow using
  training polygons and spectral features.
- `notebooks/01_jaipur_lulc_pipeline.ipynb` — notebook-based processing
  and classification workflow.

### GIS and outputs

- `jaipur_lulc.qgz` — QGIS project with relative local data dependencies.
- `outputs/jaipur_lulc_2026.tif` — current working LULC raster.
- `outputs/jaipur_lulc_preview.png` — classification preview.
- `outputs/ndvi_preview.png` — NDVI visualisation.

The raster filename identifies the working output; it should not be
interpreted as evidence that the source imagery was acquired in 2026.

## Validation

The project includes ongoing Sentinel-2 granule, SCL neighbourhood, spectral, terrain illumination, Landsat cross-sensor, administrative boundary, and QGIS dependency investigations. These audits investigate uncertainty; they do not establish independent ground truth or classification accuracy.

See `outputs/exploration/repeated_99px_scl_neighbourhood_audit/README.md` for the 24 November 2024 four-granule investigation.

## Reproducibility Notes

- The QGIS project uses relative paths for its local data dependencies.
- The administrative boundary archive remains excluded pending provenance verification.
- Candidate training labels remain subject to further validation.

## Current Direction

The immediate focus is improving training-data reliability and documenting spectral and spatial uncertainties before making stronger classification claims.
