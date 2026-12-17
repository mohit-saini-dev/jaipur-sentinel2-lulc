"""Prepare a reproducible Sentinel-2 feature stack for the Jaipur study area."""

from pathlib import Path

import numpy as np
import planetary_computer as pc
import rasterio
from affine import Affine
from pystac_client import Client
from rasterio.enums import Resampling
from rasterio.warp import reproject
from rasterio.windows import from_bounds


SCENE_ID = "S2A_MSIL2A_20240423T052651_R105_T43REK_20240423T113504"
COLLECTION_ID = "sentinel-2-l2a"

TARGET_CRS = "EPSG:32643"
STUDY_BOUNDS = (571500.0, 2966500.0, 591500.0, 2988500.0)
TARGET_WIDTH = 2000
TARGET_HEIGHT = 2200
TARGET_TRANSFORM = Affine(
    10.0, 0.0, 571500.0,
    0.0, -10.0, 2988500.0,
)

OUTPUT_DIR = Path("outputs/features")
FEATURE_PATH = OUTPUT_DIR / "sentinel2_features_10m.tif"
SCL_PATH = OUTPUT_DIR / "sentinel2_scl_10m.tif"
QA_PATH = OUTPUT_DIR / "sentinel2_qa_10m.tif"

REFLECTANCE_BANDS = ["B02", "B03", "B04", "B08", "B11", "B12"]
FEATURE_NAMES = REFLECTANCE_BANDS + ["NDVI", "NDWI"]
NODATA = -9999.0

# SCL classes excluded from the primary analysis mask.
EXCLUDED_SCL = [0, 1, 3, 8, 9, 10, 11]
REVIEW_SCL = [2, 7]


def check_window(src, resolution):
    """Return a study-area window after checking exact grid alignment."""
    if resolution not in (10, 20):
        raise ValueError(f"Unsupported source resolution: {resolution} m.")

    expected_transform = Affine(
        resolution, 0.0, STUDY_BOUNDS[0],
        0.0, -resolution, STUDY_BOUNDS[3],
    )

    if src.crs is None or src.crs.to_string() != TARGET_CRS:
        raise ValueError(f"Unexpected CRS: {src.crs}")

    if not (
        src.bounds.left <= STUDY_BOUNDS[0]
        and src.bounds.bottom <= STUDY_BOUNDS[1]
        and src.bounds.right >= STUDY_BOUNDS[2]
        and src.bounds.top >= STUDY_BOUNDS[3]
    ):
        raise ValueError("Source asset does not cover the study area.")

    window = from_bounds(*STUDY_BOUNDS, transform=src.transform)
    window = window.round_offsets().round_lengths()

    if src.window_transform(window) != expected_transform:
        raise ValueError(
            f"{resolution} m source grid is not aligned with the target grid."
        )

    expected_width = TARGET_WIDTH * 10 // resolution
    expected_height = TARGET_HEIGHT * 10 // resolution

    if int(window.width) != expected_width or int(window.height) != expected_height:
        raise ValueError(f"Unexpected {resolution} m window dimensions: {window}")

    return window, expected_transform


def convert_dn_to_reflectance(raw):
    """Convert Sentinel-2 DN to float32 reflectance; preserve DN 0 as NaN."""
    if raw.dtype != np.uint16:
        raise ValueError(
            f"Sentinel-2 DN input must be uint16; received {raw.dtype}"
        )

    result = np.full(raw.shape, np.nan, dtype=np.float32)
    valid = raw != 0
    result[valid] = (
        raw[valid].astype(np.float32) - 1000.0
    ) / 10000.0
    return result


def check_source_metadata(src, expected_dtype, asset_name):
    """Validate the source raster band count, data type, and NoData value."""
    if (
        src.count != 1
        or src.dtypes[0] != expected_dtype
        or src.nodata != 0
    ):
        raise ValueError(
            f"Unexpected data type or NoData for {asset_name}."
        )


def read_reflectance(scene, band):
    """Read a 10 m band and convert DN to reflectance, preserving NoData."""
    with rasterio.open(scene.assets[band].href) as src:
        window, _ = check_window(src, 10)

        check_source_metadata(src, "uint16", band)

        raw = src.read(1, window=window)

    return convert_dn_to_reflectance(raw)


def read_resampled_continuous(scene, band):
    """Read a 20 m reflectance band and bilinearly resample to 10 m."""
    with rasterio.open(scene.assets[band].href) as src:
        window, source_transform = check_window(src, 20)

        check_source_metadata(src, "uint16", band)

        raw = src.read(1, window=window)

    source = convert_dn_to_reflectance(raw)

    destination = np.full(
        (TARGET_HEIGHT, TARGET_WIDTH), np.nan, dtype=np.float32
    )

    reproject(
        source=source,
        destination=destination,
        src_transform=source_transform,
        src_crs=TARGET_CRS,
        src_nodata=np.nan,
        dst_transform=TARGET_TRANSFORM,
        dst_crs=TARGET_CRS,
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
        init_dest_nodata=True,
    )

    return destination


def read_scl(scene):
    """Read SCL and resample categorically using nearest neighbour."""
    with rasterio.open(scene.assets["SCL"].href) as src:
        window, source_transform = check_window(src, 20)

        check_source_metadata(src, "uint8", "SCL")

        source = src.read(1, window=window)

    destination = np.zeros(
        (TARGET_HEIGHT, TARGET_WIDTH), dtype=np.uint8
    )

    reproject(
        source=source,
        destination=destination,
        src_transform=source_transform,
        src_crs=TARGET_CRS,
        src_nodata=0,
        dst_transform=TARGET_TRANSFORM,
        dst_crs=TARGET_CRS,
        dst_nodata=0,
        resampling=Resampling.nearest,
        init_dest_nodata=True,
    )

    return destination


def safe_normalized_difference(first, second):
    """Calculate (first - second) / (first + second), avoiding invalid values."""
    first = np.asarray(first)
    second = np.asarray(second)

    if first.shape != second.shape:
        raise ValueError(
            f"Input shapes must match; received {first.shape} and {second.shape}"
        )

    denominator = first + second
    result = np.full(first.shape, np.nan, dtype=np.float32)

    valid = (
        np.isfinite(first)
        & np.isfinite(second)
        & np.isfinite(denominator)
        & (denominator != 0)
    )

    np.divide(
        first - second,
        denominator,
        out=result,
        where=valid,
    )

    return result


def write_features(features):
    if len(features) != len(FEATURE_NAMES):
        raise ValueError(
            f"Expected {len(FEATURE_NAMES)} feature arrays, "
            f"received {len(features)}"
        )

    features = [np.asarray(array) for array in features]

    for name, array in zip(FEATURE_NAMES, features):
        if array.shape != (TARGET_HEIGHT, TARGET_WIDTH):
            raise ValueError(
                f"Feature {name} has shape {array.shape}; "
                f"expected {(TARGET_HEIGHT, TARGET_WIDTH)}"
            )

        if (
            not np.issubdtype(array.dtype, np.number)
            or np.issubdtype(array.dtype, np.complexfloating)
        ):
            raise ValueError(
                f"Feature {name} must have a real numeric dtype; "
                f"received {array.dtype}"
            )

        if np.any(np.isinf(array)):
            raise ValueError(
                f"Feature {name} contains infinite values"
            )

    profile = {
        "driver": "GTiff",
        "width": TARGET_WIDTH,
        "height": TARGET_HEIGHT,
        "count": len(FEATURE_NAMES),
        "dtype": "float32",
        "crs": TARGET_CRS,
        "transform": TARGET_TRANSFORM,
        "nodata": NODATA,
        "compress": "deflate",
        "predictor": 3,
        "tiled": True,
        "blockxsize": 256,
        "blockysize": 256,
    }

    with rasterio.open(FEATURE_PATH, "w", **profile) as dst:
        for index, (name, array) in enumerate(
            zip(FEATURE_NAMES, features), start=1
        ):
            dst.write(np.where(np.isfinite(array), array, NODATA), index)
            dst.set_band_description(index, name)


def write_scl(scl):
    scl = np.asarray(scl)

    if scl.shape != (TARGET_HEIGHT, TARGET_WIDTH):
        raise ValueError(
            f"SCL array has shape {scl.shape}; "
            f"expected {(TARGET_HEIGHT, TARGET_WIDTH)}"
        )

    if scl.dtype != np.uint8:
        raise ValueError(
            f"SCL array must have dtype uint8; received {scl.dtype}"
        )

    profile = {
        "driver": "GTiff",
        "width": TARGET_WIDTH,
        "height": TARGET_HEIGHT,
        "count": 1,
        "dtype": "uint8",
        "crs": TARGET_CRS,
        "transform": TARGET_TRANSFORM,
        "nodata": 0,
        "compress": "deflate",
        "tiled": True,
        "blockxsize": 256,
        "blockysize": 256,
    }

    with rasterio.open(SCL_PATH, "w", **profile) as dst:
        dst.write(scl, 1)
        dst.set_band_description(1, "SCL_nearest_10m")


def write_qa(source_valid, analysis_valid, review_flag):
    expected_shape = (TARGET_HEIGHT, TARGET_WIDTH)

    for name, array in (
        ("source_valid", source_valid),
        ("analysis_valid", analysis_valid),
        ("review_flag", review_flag),
    ):
        if np.shape(array) != expected_shape:
            raise ValueError(
                f"{name} has shape {np.shape(array)}; "
                f"expected {expected_shape}"
            )

        if np.asarray(array).dtype != np.bool_:
            raise ValueError(
                f"{name} must have Boolean dtype; "
                f"received {np.asarray(array).dtype}"
            )

    if np.any(analysis_valid & ~source_valid):
        raise ValueError("analysis_valid cannot include source-invalid pixels")

    if np.any(review_flag & ~source_valid):
        raise ValueError("review_flag cannot include source-invalid pixels")

    profile = {
        "driver": "GTiff",
        "width": TARGET_WIDTH,
        "height": TARGET_HEIGHT,
        "count": 3,
        "dtype": "uint8",
        "crs": TARGET_CRS,
        "transform": TARGET_TRANSFORM,
        "compress": "deflate",
        "tiled": True,
        "blockxsize": 256,
        "blockysize": 256,
    }

    with rasterio.open(QA_PATH, "w", **profile) as dst:
        dst.write(source_valid.astype(np.uint8), 1)
        dst.write(analysis_valid.astype(np.uint8), 2)
        dst.write(review_flag.astype(np.uint8), 3)

        dst.set_band_description(1, "source_data_valid")
        dst.set_band_description(2, "primary_analysis_valid")
        dst.set_band_description(3, "scl_review_flag")


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print("Connecting to Planetary Computer...")
    catalog = Client.open(
        "https://planetarycomputer.microsoft.com/api/stac/v1",
        modifier=pc.sign_inplace,
    )
    collection = catalog.get_collection(COLLECTION_ID)
    scene = collection.get_item(SCENE_ID)

    if scene is None:
        raise RuntimeError(f"Scene not found: {SCENE_ID}")

    print(f"Scene: {scene.id}")
    print(f"Acquisition: {scene.datetime}")
    print(f"Tile cloud metadata: {scene.properties.get('eo:cloud_cover')}")

    features_by_name = {}

    for band in ["B02", "B03", "B04", "B08"]:
        print(f"Reading {band} at 10 m...")
        features_by_name[band] = read_reflectance(scene, band)

    for band in ["B11", "B12"]:
        print(f"Reading and resampling {band} from 20 m...")
        features_by_name[band] = read_resampled_continuous(scene, band)

    print("Calculating NDVI and NDWI...")
    features_by_name["NDVI"] = safe_normalized_difference(
        features_by_name["B08"], features_by_name["B04"]
    )
    features_by_name["NDWI"] = safe_normalized_difference(
        features_by_name["B03"], features_by_name["B08"]
    )

    features = [features_by_name[name] for name in FEATURE_NAMES]

    print("Reading and resampling SCL...")
    scl = read_scl(scene)

    all_spectral_valid = np.logical_and.reduce(
        [np.isfinite(features_by_name[name]) for name in REFLECTANCE_BANDS]
    )
    source_valid = all_spectral_valid & (scl != 0)

    excluded = np.isin(scl, EXCLUDED_SCL)
    review_flag = np.isin(scl, REVIEW_SCL) & source_valid
    analysis_valid = source_valid & ~excluded

    print("Writing feature, SCL and QA rasters...")
    write_features(features)
    write_scl(scl)
    write_qa(source_valid, analysis_valid, review_flag)

    print("\n===== FEATURE PREPARATION SUMMARY =====")
    print(f"Output dimensions: {TARGET_WIDTH} x {TARGET_HEIGHT}")
    print(f"CRS: {TARGET_CRS}")
    print(f"Feature bands: {', '.join(FEATURE_NAMES)}")
    print(f"Source-valid pixels: {int(source_valid.sum()):,}")
    print(f"Primary-analysis-valid pixels: {int(analysis_valid.sum()):,}")
    print(f"SCL review pixels: {int(review_flag.sum()):,}")

    print("\nReflectance values above 1:")
    for name in REFLECTANCE_BANDS:
        array = features_by_name[name]
        count = int(np.count_nonzero(np.isfinite(array) & (array > 1)))
        print(f"  {name}: {count:,}")

    print("\nInvalid feature values:")
    for name in FEATURE_NAMES:
        count = int(np.count_nonzero(~np.isfinite(features_by_name[name])))
        print(f"  {name}: {count:,}")

    print("\nCreated:")
    print(f"  {FEATURE_PATH}")
    print(f"  {SCL_PATH}")
    print(f"  {QA_PATH}")
    print("\nNote: SCL review flags are not automatic exclusions beyond the")
    print("documented primary-analysis mask. Inspect classes 2 and 7 separately.")


if __name__ == "__main__":
    main()
