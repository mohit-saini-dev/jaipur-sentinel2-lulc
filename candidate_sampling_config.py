"""Configuration for distributed Jaipur training-candidate sampling."""

from pathlib import Path

STUDY_AREA_PATH = Path("data/study_area/jaipur_study_area.geojson")
PLANNING_ZONES_PATH = Path("data/study_area/jaipur_planning_zones.geojson")
RASTER_PATH = Path("outputs/jaipur_fcc_premonsoon.tif")

ZONE_NAME_FIELD = "ZONE_NAME"

MIN_ZONE_OVERLAP_KM2 = 10.0
TARGET_CANDIDATE_COUNT = 250
RANDOM_SEED = 42

CANDIDATE_CLASSES = (
    "water",
    "vegetation",
    "built_up",
    "barren",
)
