# Terrain Illumination QA — 24 November 2024

## Objective

Investigate whether terrain orientation and illumination could contribute to the November 2024 Sentinel-2 SCL disagreement footprints.

## Inputs and processing

- Elevation source: Copernicus DEM GLO-30 DSM.
- Processed DEM: `data/terrain/processed/jaipur_dem_utm43n_30m.tif`.
- CRS: EPSG:32643.
- Grid: 68 × 68 cells at 30 m.
- Terrain derivatives: GDAL `gdaldem`, Horn algorithm, edge computation enabled.
- Slope: degrees.
- Aspect: degrees clockwise from north.
- Hillshade: solar azimuth 161°, elevation 40°, vertical and horizontal scale 1.
- Target geometries: `outputs/exploration/nov24_dark_notveg_clusters.geojson`, transformed from WGS84 to EPSG:32643.
- Surrounding comparison: 90 m exterior buffer ring, excluding the target footprint.
- Raster inclusion: pixel-centre inclusion (`all_touched=False`).

## Spatial coverage

This DEM is a small exploratory crop for the November 2024
SCL-disagreement investigation. It is not a terrain model covering
the full 10 m Jaipur Sentinel-2 study grid.

The processed DEM covers approximately 2.04 km × 2.04 km
in EPSG:32643. Cluster 1 intersects this crop and was assessed;
cluster 56 falls outside its extent and remains unassessed.

Do not use this crop as a full-study-area terrain input.

## Results

### Cluster 1 — 99 Sentinel-2 pixels

The footprint intersects 44 DEM cells; its 90 m ring intersects 131 cells.

| Metric | Target mean | Ring mean |
|---|---:|---:|
| Slope | 29.15° | 21.72° |
| Aspect (circular mean) | 347.54° | 329.56° |
| Hillshade | 56.50 | 141.93 |

The target is steeper and substantially darker in the modelled illumination than its surrounding ring. This is consistent with terrain-related reduced illumination and warrants further investigation.

### Cluster 56 — 126 Sentinel-2 pixels

The footprint and its surrounding ring are outside the current DEM crop. No terrain statistics could be calculated. This cluster is not assessed.

## Interpretation and limitations

- The cluster 1 result supports a terrain-illumination hypothesis; it does not prove that terrain shadow caused the Sentinel-2 SCL disagreement.
- Hillshade is a modelled illumination index, not measured surface reflectance or a direct shadow classification.
- The solar geometry is approximate (161° azimuth, 40° elevation).
- The 30 m DSM cannot resolve fine-scale terrain, vegetation canopy, or individual 10 m Sentinel-2 pixel conditions.
- The 68 × 68 DEM crop is too small to assess cluster 56 and broader terrain context.
- Aspect means are calculated circularly to handle the 0°/360° boundary.
- The 90 m ring is a local comparison, not a matched land-cover control.

## Reproduction

Terrain derivatives were generated with:

```bash
DEM="data/terrain/processed/jaipur_dem_utm43n_30m.tif"
OUT="outputs/exploration/terrain_illumination_20241124"

gdaldem slope "$DEM" "$OUT/slope_degrees.tif" -compute_edges -alg Horn -co COMPRESS=DEFLATE
gdaldem aspect "$DEM" "$OUT/aspect_degrees.tif" -compute_edges -alg Horn -co COMPRESS=DEFLATE
gdaldem hillshade "$DEM" "$OUT/hillshade_sun_161_40.tif" -az 161 -alt 40 -z 1 -s 1 -compute_edges -alg Horn -co COMPRESS=DEFLATE

```

Run the audit statistics script with:

```bash
python outputs/exploration/audit_terrain_illumination.py
```
