
import geopandas as gpd
import numpy as np
import rasterio
from rasterio.mask import mask
from polygon_utils import prepare_polygon_geometry

# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

VECTOR_PATH = "data/training_v1.gpkg"
LAYER_NAME = "training_v1"
RASTER_PATH = "outputs/jaipur_fcc_premonsoon.tif"

BUFFER_METRES = 5
MIN_VALID_PIXELS = 10

# Sentinel-2 L2A, processing baseline 05.10 (2024)
# Reflectance = (DN - 1000) / 10000

# --------------------------------------------------
# LOAD DATA
# --------------------------------------------------

gdf = gpd.read_file(VECTOR_PATH, layer=LAYER_NAME)

required_fields = [
    "poly_id", "class_id", "class_name",
    "subtype", "status", "site_id"
]

missing = [f for f in required_fields if f not in gdf.columns]
if missing:
    raise ValueError(f"Missing required fields: {missing}")

print("\n========== TRAINING POLYGON AUDIT ==========")
print("Total records:", len(gdf))

# Exclude rejected polygons and keep candidate samples
candidates = gdf[
    gdf["status"].astype(str).str.strip().str.lower()
    == "candidate"
].copy()

print("Candidate polygons:", len(candidates))
print("Rejected / other records:", len(gdf) - len(candidates))

# --------------------------------------------------
# AUDIT EACH POLYGON
# --------------------------------------------------

results = []

with rasterio.open(RASTER_PATH) as src:

    if candidates.crs != src.crs:
        candidates = candidates.to_crs(src.crs)

    pixel_area_m2 = abs(src.transform.a * src.transform.e)

    for _, feature in candidates.iterrows():

        poly_id = feature["poly_id"]
        subtype = feature["subtype"]
        site_id = feature["site_id"]
        geom = feature.geometry

        print(f"\nProcessing: {poly_id}")

        geom = prepare_polygon_geometry(geom)

        if geom is None:
            print("  SKIPPED: Empty, invalid, or non-polygon geometry")
            continue

        if BUFFER_METRES > 0:
            inner_geom = geom.buffer(-BUFFER_METRES)
        else:
            inner_geom = geom

        if inner_geom.is_empty:
            print("  SKIPPED: Polygon erased by inward buffer")
            continue

        try:
            arr, _ = mask(
                src,
                [inner_geom],
                crop=True,
                filled=False
            )
        except ValueError:
            print("  SKIPPED: Polygon does not overlap raster")
            continue

        # Require valid, positive values in all three bands
        data = arr.data.astype("float32")
        valid = ~np.ma.getmaskarray(arr).any(axis=0)
        valid &= np.all(data > 0, axis=0)

        if valid.sum() < MIN_VALID_PIXELS:
            print(
                f"  SKIPPED: Only {valid.sum()} valid pixels"
            )
            continue

        nir_dn = data[0][valid]
        red_dn = data[1][valid]
        green_dn = data[2][valid]

        # Convert DN to surface reflectance
        nir = (nir_dn - 1000) / 10000
        red = (red_dn - 1000) / 10000
        green = (green_dn - 1000) / 10000

        denominator = nir + red
        ndvi = np.divide(
            nir - red,
            denominator,
            out=np.full_like(nir, np.nan),
            where=np.abs(denominator) > 1e-6
        )

        ndvi = ndvi[np.isfinite(ndvi)]

        if len(ndvi) < MIN_VALID_PIXELS:
            print("  SKIPPED: Insufficient valid NDVI pixels")
            continue

        record = {
            "poly_id": poly_id,
            "site_id": site_id,
            "subtype": subtype,
            "pixels": int(valid.sum()),
            "area_km2": valid.sum() * pixel_area_m2 / 1_000_000,
            "NDVI_P5": np.percentile(ndvi, 5),
            "NDVI_P50": np.percentile(ndvi, 50),
            "NDVI_P95": np.percentile(ndvi, 95),
            "NIR_median": np.median(nir),
            "Red_median": np.median(red),
            "Green_median": np.median(green),
            "NDVI_gt_03_pct": 100 * np.mean(ndvi > 0.3)
        }

        results.append(record)

# --------------------------------------------------
# PRINT RESULTS
# --------------------------------------------------

print("\n\n========== INDIVIDUAL POLYGON RESULTS ==========")

if not results:
    print("No polygons passed the audit.")
else:
    result_df = gpd.pd.DataFrame(results)

    with np.printoptions(precision=3):
        print(result_df.to_string(
            index=False,
            float_format=lambda x: f"{x:.3f}"
        ))

    print("\n\n========== SITE / SUBTYPE SUMMARY ==========")

    summary = result_df.groupby(
        ["site_id", "subtype"]
    ).agg(
        polygons=("poly_id", "count"),
        total_pixels=("pixels", "sum"),
        NDVI_P5=("NDVI_P5", "mean"),
        NDVI_P50=("NDVI_P50", "mean"),
        NDVI_P95=("NDVI_P95", "mean"),
        NIR_median=("NIR_median", "mean"),
        Red_median=("Red_median", "mean"),
        Green_median=("Green_median", "mean")
    ).reset_index()

    print(summary.to_string(
        index=False,
        float_format=lambda x: f"{x:.3f}"

    ))

print("\n========== AUDIT COMPLETE ==========")

