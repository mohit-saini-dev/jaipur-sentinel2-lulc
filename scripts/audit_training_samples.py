"""Generate reproducible training eligibility and spatial grouping reports."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd

from training_sample_audit import audit_training_samples


REPORT_DIR = Path("outputs/reports")
CSV_PATH = REPORT_DIR / "training_sample_audit.csv"
REPORT_PATH = REPORT_DIR / "training_sample_audit.md"


def main():
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    result = audit_training_samples()

    result.drop(columns="geometry").to_csv(CSV_PATH, index=False)

    contributing = result[result["usable_pixels"] > 0]
    class_summary = (
        result.groupby(["class_id", "class_name"], dropna=False)
        .agg(
            polygons=("poly_id", "count"),
            contributing=("usable_pixels", lambda values: int((values > 0).sum())),
            pixels=("usable_pixels", "sum"),
        )
        .reset_index()
    )

    group_summary = (
        contributing.groupby("spatial_group")
        .agg(
            polygons=("poly_id", "count"),
            classes=("class_id", lambda values: ", ".join(map(str, sorted(values.unique())))),
            pixels=("usable_pixels", "sum"),
        )
        .reset_index()
    )

    lines = [
        "# Training Sample Eligibility and Spatial Grouping Audit",
        "",
        "## Method",
        "",
        "- Source: `data/training_v1.gpkg`, layer `training_v1`.",
        "- Only polygons with `status=candidate` are evaluated.",
        "- A pixel must have finite, non-nodata values in every feature band.",
        "- QA `source_data_valid` and `primary_analysis_valid` must both equal 1.",
        "- SCL class 7 is excluded; SCL class 2 is retained for experimental inclusion.",
        "- Pixel inclusion uses pixel centres (`all_touched=False`).",
        "- Spatial groups are connected components of polygons separated by no more than 1,000 m.",
        "- Group membership is transitive; a group's overall diameter can exceed 1,000 m.",
        "",
        "## Overall results",
        "",
        f"- Candidate polygons: **{len(result)}**",
        f"- Contributing polygons: **{len(contributing)}**",
        f"- Polygons with zero usable pixels: **{len(result) - len(contributing)}**",
        f"- Usable training pixels: **{int(result['usable_pixels'].sum()):,}**",
        f"- Spatial groups: **{contributing['spatial_group'].nunique()}**",
        "",
        "## Class representation",
        "",
        "| Class ID | Class | Candidate polygons | Contributing polygons | Usable pixels |",
        "|---:|---|---:|---:|---:|",
    ]

    for row in class_summary.itertuples(index=False):
        lines.append(
            f"| {row.class_id} | {row.class_name} | {row.polygons} "
            f"| {row.contributing} | {int(row.pixels):,} |"
        )

    lines.extend([
        "",
        "## Spatial groups",
        "",
        "| Group | Polygons | Class IDs | Usable pixels |",
        "|---:|---:|---|---:|",
    ])

    for row in group_summary.itertuples(index=False):
        lines.append(
            f"| {int(row.spatial_group)} | {row.polygons} "
            f"| {row.classes} | {int(row.pixels):,} |"
        )

    zero_rows = result[result["usable_pixels"] == 0]
    lines.extend([
        "",
        "## Zero-pixel polygons",
        "",
    ])

    if zero_rows.empty:
        lines.append("None.")
    else:
        lines.extend([
            "| Polygon | Class | Status | Usable pixels |",
            "|---|---|---|---:|",
        ])
        for row in zero_rows.itertuples(index=False):
            lines.append(
                f"| {row.poly_id} | {row.class_name} | {row.status} | 0 |"
            )

    lines.extend([
        "",
        "## Interpretation and limitations",
        "",
        "- This is a sample eligibility and spatial grouping audit, not a classification accuracy assessment.",
        "- The 1,000 m grouping distance is a provisional development choice, not an empirically estimated spatial autocorrelation range.",
        "- Connected components can span distances greater than the threshold through transitive links.",
        "- Water occurs in only two contributing groups, each represented by one polygon. Robust four-class grouped cross-validation is therefore not supported by this sample.",
        "- WAT001 remains labelled Water in the source dataset but contributes no pixels because all its pixels are SCL class 7. Its label and geometry have not been changed.",
        "- SCL class 2 pixels are retained experimentally; this does not independently establish their land-cover labels.",
        "- These groups support cautious internal development checks only. They do not provide independent ground truth or a reliable four-class accuracy estimate.",
        "",
        "## Reproduction",
        "",
        "```bash",
        "python scripts/audit_training_samples.py",
        "```",
        "",
        f"Generated files: `{CSV_PATH}` and `{REPORT_PATH}`.",
        "",
    ])

    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(f"CSV report: {CSV_PATH}")
    print(f"Markdown report: {REPORT_PATH}")
    print(f"Polygons: {len(result)}")
    print(f"Contributing polygons: {len(contributing)}")
    print(f"Usable pixels: {int(result['usable_pixels'].sum())}")
    print(f"Spatial groups: {contributing['spatial_group'].nunique()}")


if __name__ == "__main__":
    main()
