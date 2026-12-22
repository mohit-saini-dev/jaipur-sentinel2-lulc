from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.transform import rowcol

CANDIDATES_PATH = Path("outputs/exploration/candidate_review_template.geojson")
TRAINING_PATH = Path("data/jaipur_training.geojson")
RASTER_PATH = Path("outputs/jaipur_lulc_2026.tif")
OUTPUT_PATH = Path("outputs/exploration/candidate_screening.csv")

CLASS_NAMES = {
    1: "Water",
    2: "Vegetation",
    3: "Built-up",
    4: "Barren",
}


def main():
    candidates = gpd.read_file(CANDIDATES_PATH)
    training = gpd.read_file(TRAINING_PATH)

    if candidates.crs is None:
        raise ValueError("Candidate file has no CRS.")

    if training.crs is None:
        raise ValueError("Training file has no CRS.")

    training = training.to_crs(candidates.crs)

    overlaps = gpd.sjoin(
        candidates[["candidate_id", "geometry"]],
        training[["geometry"]],
        how="inner",
        predicate="within",
    )
    overlapping_ids = set(overlaps["candidate_id"])

    results = []

    with rasterio.open(RASTER_PATH) as src:
        raster = src.read(1)
        nodata = src.nodata
        projected = candidates.to_crs(src.crs)

        for (_, candidate), (_, point) in zip(
            candidates.iterrows(), projected.iterrows()
        ):
            x, y = point.geometry.x, point.geometry.y
            row, col = rowcol(src.transform, x, y)

            if not (0 <= row < src.height and 0 <= col < src.width):
                raise ValueError(
                    f"{candidate['candidate_id']} falls outside raster bounds."
                )

            center_value = int(raster[row, col])
            center_class = CLASS_NAMES.get(center_value, "NoData/Unknown")

            window = raster[
                max(0, row - 2):min(src.height, row + 3),
                max(0, col - 2):min(src.width, col + 3),
            ]

            valid = window[window != 0]
            if nodata is not None:
                valid = valid[valid != nodata]

            if valid.size:
                values, counts = np.unique(valid, return_counts=True)
                dominant_value = int(values[np.argmax(counts)])
                dominant_class = CLASS_NAMES.get(
                    dominant_value, "NoData/Unknown"
                )
                agreement = round(100 * counts.max() / valid.size, 1)
            else:
                dominant_class = "NoData/Unknown"
                agreement = None

            training_overlap = candidate["candidate_id"] in overlapping_ids

            if valid.size == 0:
                note = "No valid raster pixels in neighbourhood"
            elif training_overlap:
                note = "Overlaps existing training polygon"
            elif agreement < 80:
                note = "Neighbourhood agreement below 80%"
            else:
                note = "Check FCC imagery; prediction is preliminary"

            results.append({
                "candidate_id": candidate["candidate_id"],
                "zone_name": candidate.get("zone_name"),
                "candidate_class": candidate.get("candidate_class"),
                "center_predicted_class": center_class,
                "neighborhood_dominant_class": dominant_class,
                "neighborhood_agreement_pct": agreement,
                "valid_pixels_5x5": int(valid.size),
                "training_overlap": training_overlap,
                "screening_note": note,
            })

    report = pd.DataFrame(results)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    report.to_csv(OUTPUT_PATH, index=False)

    print("Candidates screened:", len(report))
    print("Training polygon overlaps:", report["training_overlap"].sum())
    print(
        "Agreement below 80%:",
        (report["neighborhood_agreement_pct"] < 80).sum(),
    )
    print(
        "No valid neighbourhood:",
        report["neighborhood_agreement_pct"].isna().sum(),
    )
    print("\nPredicted neighbourhood classes:")
    print(report["neighborhood_dominant_class"].value_counts().to_string())
    print("\nSaved:", OUTPUT_PATH)


if __name__ == "__main__":
    main()
