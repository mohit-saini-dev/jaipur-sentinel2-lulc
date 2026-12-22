from pathlib import Path

import geopandas as gpd
import pandas as pd

CANDIDATES_PATH = Path(
    "outputs/exploration/candidate_review_template.geojson"
)
SCREENING_PATH = Path(
    "outputs/exploration/candidate_screening.csv"
)
OUTPUT_PATH = Path(
    "outputs/exploration/candidate_priority_review.geojson"
)


def main():
    candidates = gpd.read_file(CANDIDATES_PATH)
    screening = pd.read_csv(SCREENING_PATH)

    report = candidates.merge(
        screening,
        on=["candidate_id", "zone_name", "candidate_class"],
        how="left",
        validate="one_to_one",
    )

    if report["neighborhood_agreement_pct"].isna().any():
        raise ValueError("Some candidates are missing screening results.")

    report["review_priority"] = "P3"
    report.loc[
        report["neighborhood_agreement_pct"] < 80,
        "review_priority",
    ] = "P2"

    p1 = (
        (report["neighborhood_agreement_pct"] <= 60)
        | (
            report["center_predicted_class"]
            != report["neighborhood_dominant_class"]
        )
        | report["training_overlap"]
    )

    report.loc[p1, "review_priority"] = "P1"

    def priority_reason(row):
        reasons = []

        if row["training_overlap"]:
            reasons.append("Training polygon overlap")

        if row["neighborhood_agreement_pct"] <= 60:
            reasons.append("Agreement <=60%")

        if (
            row["center_predicted_class"]
            != row["neighborhood_dominant_class"]
        ):
            reasons.append("Center/neighborhood disagreement")

        if not reasons and row["neighborhood_agreement_pct"] < 80:
            reasons.append("Agreement below 80%")

        if not reasons:
            reasons.append("No automatic high-priority flag")

        return "; ".join(reasons)

    report["priority_reason"] = report.apply(priority_reason, axis=1)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    report.to_file(OUTPUT_PATH, driver="GeoJSON")

    print("Exported candidates:", len(report))
    print("\nPriority counts:")
    print(report["review_priority"].value_counts().sort_index().to_string())

    print("\nOriginal review statuses:")
    print(report["review_status"].value_counts().to_string())

    print("\nSaved:", OUTPUT_PATH)


if __name__ == "__main__":
    main()
