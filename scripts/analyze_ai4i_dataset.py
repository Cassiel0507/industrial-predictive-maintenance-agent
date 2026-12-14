"""Generate a reproducible profile and charts from a local official AI4I CSV."""

import argparse
import json
import logging
import math
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from industrial_maintenance.data.analysis import (  # noqa: E402
    FAILURE_MODE_LABELS,
    SENSOR_FEATURES,
    AI4IAnalysis,
    AnalysisInputError,
    analyze_ai4i_dataframe,
)

logger = logging.getLogger(__name__)
UCI_DATASET_URL = (
    "https://archive.ics.uci.edu/dataset/601/"
    "ai4i+2020+predictive+maintenance+dataset"
)
DATASET_DOI = "10.24432/C5HS5C"
DATASET_LICENSE = "CC BY 4.0"
DATASET_LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"
DEFAULT_INPUT = PROJECT_ROOT / "data" / "raw" / "ai4i2020.csv"
DEFAULT_OUTPUT = PROJECT_ROOT / "reports"


def _json_safe(value: Any) -> Any:
    """Convert NumPy scalars and non-finite numbers into strict JSON values."""
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if value is pd.NA:
        return None
    if isinstance(value, np.generic):
        return _json_safe(value.item())
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _markdown_table(data: pd.DataFrame) -> str:
    """Render a small DataFrame without requiring an extra table package."""
    if data.empty:
        return "_No rows._"
    columns = [str(column) for column in data.columns]
    rows = [
        ["—" if pd.isna(value) else str(value) for value in row]
        for row in data.itertuples(index=False, name=None)
    ]
    lines = [
        "| " + " | ".join(columns) + " |",
        "| " + " | ".join("---" for _ in columns) + " |",
    ]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    return "\n".join(lines)


def _save_charts(
    data: pd.DataFrame, analysis: AI4IAnalysis, chart_directory: Path
) -> list[str]:
    """Create portfolio-ready plots from the supplied source observations."""
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError as error:
        raise RuntimeError(
            "Chart generation requires the optional analysis dependency. "
            'Install it with: python -m pip install -e ".[analysis]"'
        ) from error

    chart_directory.mkdir(parents=True, exist_ok=True)
    generated: list[str] = []
    plt.style.use("ggplot")

    labels = analysis.label_distribution
    figure, axis = plt.subplots(figsize=(10, 5))
    positions = np.arange(len(labels))
    axis.bar(positions, labels["zero_count"], label="0: no failure")
    axis.bar(
        positions,
        labels["one_count"],
        bottom=labels["zero_count"],
        label="1: failure",
    )
    axis.set_xticks(positions, labels["label"], rotation=25, ha="right")
    axis.set_ylabel("Observations")
    axis.set_title("AI4I Failure Label Counts")
    axis.legend()
    figure.tight_layout()
    _save_figure(figure, chart_directory / "label_distribution.png")
    generated.append("charts/label_distribution.png")

    cooccurrence = analysis.failure_mode_cooccurrence
    figure, axis = plt.subplots(figsize=(7, 6))
    image = axis.imshow(cooccurrence.to_numpy(), cmap="Blues")
    axis.set_xticks(range(len(FAILURE_MODE_LABELS)), FAILURE_MODE_LABELS)
    axis.set_yticks(range(len(FAILURE_MODE_LABELS)), FAILURE_MODE_LABELS)
    axis.set_title("Failure-Mode Positive Co-occurrence Counts")
    for row in range(len(FAILURE_MODE_LABELS)):
        for column in range(len(FAILURE_MODE_LABELS)):
            axis.text(
                column,
                row,
                str(int(cooccurrence.iloc[row, column])),
                ha="center",
                va="center",
            )
    figure.colorbar(image, ax=axis, label="Rows with both labels = 1")
    figure.tight_layout()
    _save_figure(figure, chart_directory / "failure_mode_cooccurrence.png")
    generated.append("charts/failure_mode_cooccurrence.png")

    combinations = analysis.failure_mode_combinations.sort_values(
        "row_count", ascending=True
    )
    figure_height = max(5, 0.34 * len(combinations))
    figure, axis = plt.subplots(figsize=(11, figure_height))
    axis.barh(combinations["combination"], combinations["row_count"])
    axis.set_xlabel("Observations")
    axis.set_title("Observed Failure-Mode Combinations")
    figure.tight_layout()
    _save_figure(figure, chart_directory / "failure_mode_combinations.png")
    generated.append("charts/failure_mode_combinations.png")

    figure, axes = plt.subplots(2, 3, figsize=(13, 8))
    for axis, feature in zip(axes.flat, SENSOR_FEATURES):
        values = pd.to_numeric(data[feature], errors="coerce").dropna()
        axis.hist(values, bins=30, color="#3572A5", alpha=0.85)
        axis.set_title(feature)
        axis.set_ylabel("Observations")
    axes.flat[-1].set_visible(False)
    figure.suptitle("AI4I Sensor Feature Distributions")
    figure.tight_layout()
    _save_figure(figure, chart_directory / "sensor_distributions.png")
    generated.append("charts/sensor_distributions.png")

    correlation = analysis.sensor_correlation
    figure, axis = plt.subplots(figsize=(8, 7))
    image = axis.imshow(correlation.to_numpy(), cmap="coolwarm", vmin=-1, vmax=1)
    axis.set_xticks(
        range(len(correlation.columns)),
        correlation.columns,
        rotation=35,
        ha="right",
    )
    axis.set_yticks(range(len(correlation.index)), correlation.index)
    axis.set_title("Sensor Feature Correlation (Pearson)")
    for row in range(len(correlation.index)):
        for column in range(len(correlation.columns)):
            value = correlation.iloc[row, column]
            annotation = "—" if pd.isna(value) else f"{value:.2f}"
            axis.text(column, row, annotation, ha="center", va="center", fontsize=8)
    figure.colorbar(image, ax=axis, label="Correlation")
    figure.tight_layout()
    _save_figure(figure, chart_directory / "sensor_correlation.png")
    generated.append("charts/sensor_correlation.png")

    figure, axes = plt.subplots(2, 3, figsize=(13, 8))
    for axis, feature in zip(axes.flat, SENSOR_FEATURES):
        groups = []
        group_labels = []
        for status in (0, 1):
            mask = pd.to_numeric(data["Machine failure"], errors="coerce").eq(status)
            values = pd.to_numeric(data.loc[mask, feature], errors="coerce").dropna()
            groups.append(values)
            group_labels.append(f"Failure={status}")
        axis.boxplot(groups, showfliers=False)
        axis.set_xticks((1, 2), group_labels)
        axis.set_title(feature)
        axis.tick_params(axis="x", labelrotation=15)
    axes.flat[-1].set_visible(False)
    figure.suptitle("Sensor Features by Machine Failure Status")
    figure.tight_layout()
    _save_figure(figure, chart_directory / "sensor_by_machine_failure.png")
    generated.append("charts/sensor_by_machine_failure.png")

    by_type = analysis.failure_modes_by_type.pivot(
        index="product_type", columns="label", values="positive_rate"
    )
    figure, axis = plt.subplots(figsize=(9, 5))
    by_type.plot(kind="bar", ax=axis)
    axis.set_ylabel("Positive rate")
    axis.set_xlabel("Product Type")
    axis.set_title("Failure-Mode Positive Rates by Product Type")
    axis.legend(title="Failure mode")
    figure.tight_layout()
    _save_figure(figure, chart_directory / "failure_modes_by_type.png")
    generated.append("charts/failure_modes_by_type.png")
    return generated


def _save_figure(figure: Any, path: Path) -> None:
    """Save and close a chart to keep batch generation memory bounded."""
    import matplotlib.pyplot as plt

    figure.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(figure)


def _recommendation(analysis: AI4IAnalysis) -> str:
    """Build cautious target guidance from observed label counts and consistency."""
    consistency = analysis.summary["machine_failure_consistency"]
    label_counts = analysis.label_distribution.set_index("label")
    positive = int(label_counts.loc["Machine failure", "one_count"])
    total_valid = int(label_counts.loc["Machine failure", "valid_count"])
    positive_rate = positive / total_valid if total_valid else float("nan")
    mode_counts = {
        row["label"]: int(row["one_count"])
        for row in analysis.label_distribution.to_dict(orient="records")
        if row["label"] in FAILURE_MODE_LABELS
    }
    rarest_label = min(mode_counts, key=mode_counts.get)
    rarest_count = mode_counts[rarest_label]
    overlap = int(
        analysis.summary["failure_mode_count_distribution"]["exactly_two"]
        + analysis.summary["failure_mode_count_distribution"]["three_or_more"]
    )

    consistency_note = (
        "The overall label equals the union of failure-mode labels for every "
        "valid-label row analyzed."
        if consistency["inconsistent_rows"] == 0
        else (
            f"{consistency['inconsistent_rows']} valid-label row(s) disagree between "
            "Machine failure and the failure-mode union; preserve and investigate "
            "these records before target reconciliation."
        )
    )
    return (
        f"- A binary `Machine failure` baseline is feasible as an independently "
        f"defined target: {positive} positive observations among {total_valid:,} "
        f"valid labels ({positive_rate:.2%} positive rate when defined). "
        f"{consistency_note}\n"
        f"- Keep TWF, HDF, PWF, OSF, and RNF as separate multilabel outputs for "
        f"analysis; {overlap} row(s) have at least two positive modes, so collapsing "
        "them into one mutually exclusive multiclass target would lose observed "
        "co-occurrence.\n"
        f"- Defer a two-stage design until the {consistency['inconsistent_rows']} "
        "label disagreements are investigated; do not reconstruct one target from "
        "the other. "
        f"`{rarest_label}` has {rarest_count} positive observation(s), the fewest "
        "among the modes, so per-mode evaluation may be unstable. Choose "
        "stratification, metrics, and confidence intervals using these actual "
        "supports; do not infer model quality from label counts.\n"
        "- Evaluate imbalanced targets with precision, recall, F1, PR-AUC, and a "
        "confusion matrix in addition to accuracy. No model metrics were computed."
    )


def _render_report(
    analysis: AI4IAnalysis,
    metadata: dict[str, Any],
    chart_paths: list[str],
) -> str:
    """Render the dataset facts, calculated results, and cautious interpretation."""
    structure = analysis.summary["dataset_structure"]
    consistency = analysis.summary["machine_failure_consistency"]
    schema_mismatches = (
        structure["missing_expected_columns"] or structure["unexpected_source_columns"]
    )
    numeric_issues = analysis.numeric_summary.loc[
        analysis.numeric_summary[
            [
                "non_numeric_count",
                "infinite_count",
                "physically_invalid_negative_count",
            ]
        ].fillna(0).any(axis=1),
        [
            "column",
            "non_numeric_count",
            "infinite_count",
            "physically_invalid_negative_count",
        ],
    ]
    issue_rows = [
        {
            "check": "Duplicate complete rows",
            "count": structure["duplicate_rows"],
        },
        {
            "check": "Rows with duplicate UDI",
            "count": structure["duplicate_udi_records"],
        },
        {
            "check": "Invalid UDI values (missing, non-positive, or non-integer)",
            "count": structure["invalid_udi_records"],
        },
        {
            "check": "Rows in duplicated Product ID groups",
            "count": structure["duplicate_product_id_records"],
        },
        {
            "check": "Invalid product type values",
            "count": sum(
                item["count"]
                for item in structure["invalid_type_value_counts"]
            ),
        },
        {
            "check": "Missing values",
            "count": sum(structure["missing_values_per_column"].values()),
        },
        {
            "check": "Rows with missing or invalid target labels",
            "count": analysis.summary["label_quality"][
                "rows_with_missing_or_invalid_labels"
            ],
        },
        {
            "check": "Product ID first-character / Type mismatches",
            "count": structure["product_id_prefix_type_check"]["mismatching_rows"],
        },
    ]
    issue_table = _markdown_table(pd.DataFrame(issue_rows))
    label_table = _markdown_table(
        analysis.label_distribution[
            [
                "label",
                "zero_count",
                "one_count",
                "negative_rate",
                "positive_rate",
                "missing_count",
                "invalid_count",
            ]
        ]
    )
    combination_table = _markdown_table(analysis.failure_mode_combinations)
    pairwise_table = _markdown_table(analysis.pairwise_cooccurrence)
    numeric_table = _markdown_table(
        analysis.numeric_summary[
            [
                "column",
                "finite_count",
                "non_numeric_count",
                "infinite_count",
                "negative_count",
                "minimum",
                "q25",
                "median",
                "mean",
                "q75",
                "maximum",
                "standard_deviation",
            ]
        ]
    )
    grouped_features_table = _markdown_table(analysis.feature_summary_by_failure)
    by_type_table = _markdown_table(analysis.failure_modes_by_type)
    schema_rows = "\n".join(
        f"| `{column}` | `{dtype}` | "
        f"{structure['missing_values_per_column'][column]} |"
        for column, dtype in structure["dtypes"].items()
    )
    schema_note = (
        "No missing or unexpected source columns were observed."
        if not schema_mismatches
        else (
            f"Missing expected columns: {structure['missing_expected_columns']}; "
            f"unexpected columns: {structure['unexpected_source_columns']}."
        )
    )
    if structure["column_order_matches_expected"]:
        schema_note += " Original column order also matches the ingestion mapping."
    else:
        schema_note += (
            " Source column order differs from the ingestion mapping; no columns "
            "were renamed or discarded during analysis."
        )
    chart_list = "\n".join(f"- ![{Path(path).stem}]({path})" for path in chart_paths)
    valid_label_rows = analysis.summary["label_quality"][
        "valid_rows_for_joint_label_analysis"
    ]
    invalid_numeric_table = (
        _markdown_table(numeric_issues)
        if not numeric_issues.empty
        else "_No non-numeric, infinite, or physically invalid negative numeric "
        "values detected._"
    )
    inconsistent_udis = analysis.summary["inconsistent_udis"]
    inconsistent_note = (
        ", ".join(str(value) for value in inconsistent_udis)
        if inconsistent_udis
        else "None."
    )
    inconsistent_file_note = (
        "Diagnostic rows: "
        "[ai4i_inconsistent_label_records.csv]"
        "(ai4i_inconsistent_label_records.csv)."
        if inconsistent_udis
        else "No inconsistent-record diagnostic file was needed."
    )
    download_date = metadata.get("downloaded_at_utc", "Not recorded")
    return f"""# AI4I 2020 Dataset Profile and Failure-Label Analysis

## Dataset provenance

- Official source: [UCI Machine Learning Repository, dataset 601]({UCI_DATASET_URL})
- DOI: [{DATASET_DOI}](https://doi.org/{DATASET_DOI})
- License: [{DATASET_LICENSE}]({DATASET_LICENSE_URL})
- Dataset description: synthetic industrial milling-machine predictive-maintenance
  scenario; not real machine telemetry or continuous machine histories.
- Download date (UTC): {download_date}
- Local source file: `{metadata.get("file_name", "ai4i2020.csv")}`
- Rows: **{structure["row_count"]:,}**; columns: **{structure["column_count"]}**
- pandas memory usage: {structure["memory_usage_bytes"]:,} bytes

## Schema and data quality

Observed columns: {", ".join(f"`{column}`" for column in structure["column_names"])}.

{schema_note}

| Column | pandas dtype | Missing |
| --- | --- | ---: |
{schema_rows}

{issue_table}

Unique Product IDs: **{structure["unique_product_id_count"]:,}**; rows in duplicated
Product ID groups: **{structure["duplicate_product_id_records"]:,}**.
Product ID is an identifier, not a continuous sensor feature; do not use it as a
model input without a documented justification. Its first character matches Type in
**{structure["product_id_prefix_type_check"]["matching_rows"]:,}** of
**{structure["product_id_prefix_type_check"]["eligible_rows"]:,}** eligible rows.
Type counts: {_markdown_table(pd.DataFrame(structure["type_value_counts"]))}

### Numeric checks

{invalid_numeric_table}

Summary statistics are calculated from finite, successfully parsed values; the
counts above retain missing, non-numeric, infinite, and negative-value issues rather
than silently dropping the source records. Negative values are flagged as physically
invalid for UDI and sensor fields expected to be non-negative; no observations were
modified or removed.

{numeric_table}

## Failure-label distributions and co-occurrence

Rates use the valid 0/1 count for each label. Invalid and missing counts are reported
separately. Joint mode analyses use {valid_label_rows:,}
rows with valid values for all six labels; rows not eligible are listed by UDI in the
JSON profile and are not rewritten.

{label_table}

Mode-count groups (zero, exactly one, exactly two, and three or more modes):
{_markdown_table(pd.DataFrame([analysis.summary["failure_mode_count_distribution"]]))}

Every observed TWF/HDF/PWF/OSF/RNF combination:

{combination_table}

Pairwise positive co-occurrence and directional conditional rates:

{pairwise_table}

### Machine failure consistency

UCI describes `Machine failure` as the overall failure indicator associated with
the mode labels. The following comparison is computed from the CSV as supplied:

- Rows where both indicate failure: {consistency["both_indicate_failure"]:,}
- Rows where both indicate no failure: {consistency["both_indicate_no_failure"]:,}
- A mode is positive while Machine failure is 0:
  {consistency["mode_positive_machine_failure_zero"]:,}
- Machine failure is 1 while all modes are 0:
  {consistency["machine_failure_one_no_mode"]:,}
- Inconsistent records: {consistency["inconsistent_rows"]:,}
- UDI values for inconsistent records: {inconsistent_note}
- {inconsistent_file_note}

Machine failure is compared with the OR of the five original indicators. No target is
overwritten or reconciled. A diagnostic CSV is emitted only if inconsistencies exist.

## Feature distributions

The sensor-only correlation matrix is in
[`ai4i_sensor_feature_correlations.csv`](ai4i_sensor_feature_correlations.csv).
It excludes target labels and is descriptive, not causal. Sensor summaries grouped
by Machine failure:

{grouped_features_table}

Failure-mode positive counts and rates by Type:

{by_type_table}

The point-wise derived variables follow the dbt mart formulas:

- `temperature_difference_k` = Process temperature [K] − Air temperature [K]
- `estimated_mechanical_power_w` = Torque [Nm] × Rotational speed [rpm] × 2π / 60

Their summary statistics are in `ai4i_derived_feature_summary.csv`; correlations
among these derived fields, tool wear, and torque are in
`ai4i_pointwise_relationship_correlations.csv`. These are point-wise descriptive
relationships, not causal findings. No temporal variables are created.

## Class imbalance and target-design implications

Accuracy alone can conceal poor detection of rare failures in an imbalanced dataset.
Later model evaluation should report precision, recall, F1, PR-AUC, and confusion
matrices, and account for each target's positive support.

{_recommendation(analysis)}

These are dataset-based recommendations only. They are not model results, and the
dataset's synthetic nature limits conclusions about real industrial equipment.

## Charts

{chart_list}

## Reproducibility

The analysis script reads the original CSV and writes the profile, tables, report,
and charts under `reports/`. Download metadata is recorded at download time. The
official source CSV remains unchanged in the Git-ignored `data/raw/` directory.
"""


def run_analysis(input_csv: Path, output_directory: Path) -> AI4IAnalysis:
    """Analyze the given source CSV and write all report artifacts."""
    if not input_csv.is_file():
        raise FileNotFoundError(
            f"Official AI4I CSV not found at {input_csv}. Run "
            "`python scripts/download_ai4i_dataset.py` first."
        )
    source_data = pd.read_csv(input_csv, low_memory=False)
    analysis = analyze_ai4i_dataframe(source_data)
    output_directory.mkdir(parents=True, exist_ok=True)
    chart_paths = _save_charts(source_data, analysis, output_directory / "charts")

    metadata_path = input_csv.with_name("ai4i2020_metadata.json")
    download_metadata: dict[str, Any] = {}
    if metadata_path.is_file():
        download_metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    download_metadata.update(
        {
            "official_dataset_url": UCI_DATASET_URL,
            "doi": DATASET_DOI,
            "license": DATASET_LICENSE,
            "license_url": DATASET_LICENSE_URL,
            "file_name": input_csv.name,
            "analysis_date_utc": datetime.now(UTC).isoformat(
                timespec="seconds"
            ),
            "row_count": len(source_data),
            "column_count": len(source_data.columns),
            "column_names": list(source_data.columns),
        }
    )
    profile = {
        "source": download_metadata,
        "analysis": analysis.summary,
    }
    (output_directory / "ai4i_dataset_profile.json").write_text(
        json.dumps(_json_safe(profile), indent=2, allow_nan=False),
        encoding="utf-8",
    )
    analysis.label_distribution.to_csv(
        output_directory / "ai4i_label_distribution.csv", index=False
    )
    analysis.failure_mode_combinations.to_csv(
        output_directory / "ai4i_failure_mode_combinations.csv", index=False
    )
    analysis.failure_mode_cooccurrence.to_csv(
        output_directory / "ai4i_failure_mode_cooccurrence.csv",
        index=True,
        index_label="label",
    )
    analysis.pairwise_cooccurrence.to_csv(
        output_directory / "ai4i_pairwise_cooccurrence.csv", index=False
    )
    analysis.numeric_summary.to_csv(
        output_directory / "ai4i_numeric_summary.csv", index=False
    )
    analysis.derived_feature_summary.to_csv(
        output_directory / "ai4i_derived_feature_summary.csv", index=False
    )
    analysis.feature_summary_by_failure.to_csv(
        output_directory / "ai4i_feature_summary_by_machine_failure.csv",
        index=False,
    )
    analysis.sensor_correlation.to_csv(
        output_directory / "ai4i_sensor_feature_correlations.csv"
    )
    analysis.pointwise_relationship_correlation.to_csv(
        output_directory / "ai4i_pointwise_relationship_correlations.csv"
    )
    analysis.failure_modes_by_type.to_csv(
        output_directory / "ai4i_failure_modes_by_type.csv", index=False
    )
    diagnostic_path = output_directory / "ai4i_inconsistent_label_records.csv"
    if not analysis.inconsistent_records.empty:
        analysis.inconsistent_records.to_csv(diagnostic_path, index=False)
    elif diagnostic_path.exists():
        diagnostic_path.unlink()

    report = _render_report(analysis, download_metadata, chart_paths)
    (output_directory / "ai4i_dataset_analysis.md").write_text(
        report, encoding="utf-8"
    )
    logger.info(
        "Analyzed %s (%d rows, %d columns); reports written to %s",
        input_csv,
        len(source_data),
        len(source_data.columns),
        output_directory,
    )
    return analysis


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    arguments = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    try:
        run_analysis(arguments.input, arguments.output)
    except AnalysisInputError as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
