"""Prepare a manual land-cover review template for candidate points."""

import geopandas as gpd

from candidate_sampling_config import (
    CANDIDATE_CLASSES,
    MIN_CANDIDATE_SEPARATION_M,
)
from candidate_spatial_validation import validate_candidate_spacing


def prepare_review_template(candidates):
    """Add manual-review fields without assigning land-cover labels."""
    required = {"candidate_id", "candidate_class"}
    missing = required.difference(candidates.columns)

    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")

    if candidates["candidate_id"].duplicated().any():
        raise ValueError("Candidate IDs must be unique")

    result = candidates.copy()

    spacing = validate_candidate_spacing(
        result,
        MIN_CANDIDATE_SEPARATION_M,
    )
    flagged_ids = set(spacing["flagged_candidate_ids"])

    result["review_status"] = "pending"
    result["reviewed_class"] = "unassigned"
    result["evidence_note"] = ""
    result["imagery_reference"] = ""
    result["spacing_flag"] = result["candidate_id"].isin(flagged_ids)
    result["review_priority"] = result["spacing_flag"].map(
        {True: "check_spacing", False: "standard"}
    )

    return result


def save_review_template(
    input_path="outputs/exploration/distributed_candidate_points.geojson",
    output_path="outputs/exploration/candidate_review_template.geojson",
):
    candidates = gpd.read_file(input_path)
    review = prepare_review_template(candidates)
    review.to_file(output_path, driver="GeoJSON")

    return review, output_path


if __name__ == "__main__":
    review, output_path = save_review_template()

    print("Review records:", len(review))
    print("Review status:", review["review_status"].value_counts().to_dict())
    print("Assigned classes:", review["reviewed_class"].value_counts().to_dict())
    print("Spacing flags:", int(review["spacing_flag"].sum()))
    print("Allowed review classes:", ", ".join(CANDIDATE_CLASSES))
    print("Saved:", output_path)
