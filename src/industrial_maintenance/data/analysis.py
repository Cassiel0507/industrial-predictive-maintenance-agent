"""Point-wise profiling and failure-label analysis for the AI4I dataset."""

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from industrial_maintenance.data.ingestion import AI4I_COLUMN_MAPPING

FAILURE_MODE_LABELS = ("TWF", "HDF", "PWF", "OSF", "RNF")
FAILURE_LABELS = ("Machine failure", *FAILURE_MODE_LABELS)
SENSOR_FEATURES = (
    "Air temperature [K]",
    "Process temperature [K]",
    "Rotational speed [rpm]",
    "Torque [Nm]",
    "Tool wear [min]",
)
NUMERIC_COLUMNS = (
    "UDI",
    *SENSOR_FEATURES,
    *FAILURE_LABELS,
)
NON_NEGATIVE_COLUMNS = set(SENSOR_FEATURES) | {"UDI"}


class AnalysisInputError(ValueError):
    """Report missing, invalid, or non-binary analysis input."""


@dataclass
class AI4IAnalysis:
    """Collected statistics and tables for one AI4I CSV file."""

    summary: dict[str, Any]
    label_distribution: pd.DataFrame
    failure_mode_combinations: pd.DataFrame
    failure_mode_cooccurrence: pd.DataFrame
    pairwise_cooccurrence: pd.DataFrame
    inconsistent_records: pd.DataFrame
    numeric_summary: pd.DataFrame
    derived_feature_summary: pd.DataFrame
    feature_summary_by_failure: pd.DataFrame
    sensor_correlation: pd.DataFrame
    pointwise_relationship_correlation: pd.DataFrame
    failure_modes_by_type: pd.DataFrame


def validate_analysis_columns(
    data: pd.DataFrame,
    required_columns: tuple[str, ...] = tuple(AI4I_COLUMN_MAPPING),
) -> None:
    """Raise a clear error if required original AI4I columns are absent."""
    missing_columns = [column for column in required_columns if column not in data]
    if missing_columns:
        raise AnalysisInputError(
            "Missing required columns: " + ", ".join(missing_columns)
        )


def validate_binary_labels(
    data: pd.DataFrame, label_columns: tuple[str, ...] = FAILURE_LABELS
) -> None:
    """Require every supplied target label to contain only 0 or 1."""
    validate_analysis_columns(data, label_columns)
    invalid_labels: list[str] = []
    for label in label_columns:
        values = pd.to_numeric(data[label], errors="coerce")
        invalid_mask = values.isna() | ~values.isin((0, 1))
        if invalid_mask.any():
            invalid_values = data.loc[invalid_mask, label].astype("string")
            displayed_values = sorted(invalid_values.fillna("<missing>").unique())
            invalid_labels.append(
                f"{label}: {int(invalid_mask.sum())} invalid value(s) "
                f"{displayed_values}"
            )
    if invalid_labels:
        raise AnalysisInputError("Failure labels must be binary (0 or 1): " + "; ".join(
            invalid_labels
        ))


def calculate_label_distribution(
    data: pd.DataFrame, *, allow_invalid: bool = False
) -> pd.DataFrame:
    """Count zeros, ones, missing, and invalid values for all six labels.

    Positive and negative rates use only rows whose value is exactly 0 or 1.
    """
    validate_analysis_columns(data, FAILURE_LABELS)
    if not allow_invalid:
        validate_binary_labels(data)

    records: list[dict[str, Any]] = []
    for label in FAILURE_LABELS:
        values = pd.to_numeric(data[label], errors="coerce")
        zero_count = int(values.eq(0).sum())
        one_count = int(values.eq(1).sum())
        missing_count = int(data[label].isna().sum())
        invalid_count = int(
            (data[label].notna() & ~values.isin((0, 1))).sum()
        )
        valid_count = zero_count + one_count
        records.append(
            {
                "label": label,
                "zero_count": zero_count,
                "one_count": one_count,
                "valid_count": valid_count,
                "missing_count": missing_count,
                "invalid_count": invalid_count,
                "negative_rate": zero_count / valid_count if valid_count else np.nan,
                "positive_rate": one_count / valid_count if valid_count else np.nan,
            }
        )
    return pd.DataFrame.from_records(records)


def calculate_failure_mode_combinations(data: pd.DataFrame) -> pd.DataFrame:
    """Count every observed combination of the five binary failure-mode labels."""
    validate_binary_labels(data, FAILURE_MODE_LABELS)
    combinations = data.loc[:, FAILURE_MODE_LABELS].astype(int)
    bit_patterns = combinations.astype(str).agg("".join, axis=1)
    mode_counts = combinations.sum(axis=1)
    readable_names = combinations.apply(
        lambda row: " + ".join(
            label for label in FAILURE_MODE_LABELS if row[label] == 1
        )
        or "No failure-mode label",
        axis=1,
    )
    result = pd.DataFrame(
        {
            "bit_pattern": bit_patterns,
            "combination": readable_names,
            "mode_count": mode_counts,
        }
    )
    grouped = (
        result.groupby(["bit_pattern", "combination", "mode_count"], as_index=False)
        .size()
        .rename(columns={"size": "row_count"})
    )
    grouped["row_rate"] = grouped["row_count"] / len(data) if len(data) else np.nan
    return grouped.sort_values(
        ["mode_count", "bit_pattern"], ascending=[True, True]
    ).reset_index(drop=True)


def calculate_pairwise_cooccurrence(data: pd.DataFrame) -> pd.DataFrame:
    """Return the symmetric count matrix for pairs of positive failure modes."""
    validate_binary_labels(data, FAILURE_MODE_LABELS)
    positive_modes = data.loc[:, FAILURE_MODE_LABELS].astype(int)
    matrix = positive_modes.T.dot(positive_modes)
    matrix.index.name = "label"
    matrix.columns.name = "label"
    return matrix


def calculate_pairwise_rates(data: pd.DataFrame) -> pd.DataFrame:
    """Calculate positive-pair counts and both directional conditional rates."""
    cooccurrence = calculate_pairwise_cooccurrence(data)
    positive_modes = data.loc[:, FAILURE_MODE_LABELS].astype(int)
    records: list[dict[str, Any]] = []
    for first_index, first_label in enumerate(FAILURE_MODE_LABELS):
        for second_label in FAILURE_MODE_LABELS[first_index + 1 :]:
            first_positive = int(positive_modes[first_label].sum())
            second_positive = int(positive_modes[second_label].sum())
            both_positive = int(cooccurrence.loc[first_label, second_label])
            records.append(
                {
                    "label_a": first_label,
                    "label_b": second_label,
                    "both_positive_count": both_positive,
                    "p_b_given_a": (
                        both_positive / first_positive if first_positive else np.nan
                    ),
                    "p_a_given_b": (
                        both_positive / second_positive if second_positive else np.nan
                    ),
                }
            )
    return pd.DataFrame.from_records(records)


def check_machine_failure_consistency(
    data: pd.DataFrame,
) -> tuple[dict[str, int], pd.DataFrame]:
    """Compare Machine failure with the union of the five mode indicators."""
    validate_analysis_columns(data, ("UDI", *FAILURE_LABELS))
    validate_binary_labels(data)

    machine_failure = data["Machine failure"].astype(int).eq(1)
    mode_union = data.loc[:, FAILURE_MODE_LABELS].astype(int).eq(1).any(axis=1)
    inconsistent = machine_failure.ne(mode_union)
    counts = {
        "rows_analyzed": len(data),
        "both_indicate_failure": int((machine_failure & mode_union).sum()),
        "both_indicate_no_failure": int((~machine_failure & ~mode_union).sum()),
        "mode_positive_machine_failure_zero": int(
            (mode_union & ~machine_failure).sum()
        ),
        "machine_failure_one_no_mode": int((machine_failure & ~mode_union).sum()),
        "inconsistent_rows": int(inconsistent.sum()),
    }
    diagnostic_columns = ["UDI", *FAILURE_LABELS]
    inconsistent_records = data.loc[inconsistent, diagnostic_columns].copy()
    inconsistent_records["mode_union"] = mode_union.loc[inconsistent].astype(int)
    return counts, inconsistent_records.reset_index(drop=True)


def calculate_numeric_summary(
    data: pd.DataFrame, columns: tuple[str, ...] = NUMERIC_COLUMNS
) -> pd.DataFrame:
    """Summarize numeric fields while reporting invalid and infinite values."""
    validate_analysis_columns(data, columns)
    records: list[dict[str, Any]] = []
    for column in columns:
        original_values = data[column]
        numeric_values = pd.to_numeric(original_values, errors="coerce")
        numeric_array = numeric_values.to_numpy(dtype=float, na_value=np.nan)
        finite_mask = np.isfinite(numeric_array)
        finite_values = numeric_values.loc[finite_mask]
        invalid_count = int(
            (original_values.notna() & numeric_values.isna()).sum()
        )
        infinite_count = int(np.isinf(numeric_array).sum())
        negative_count = int((finite_values < 0).sum())
        records.append(
            {
                "column": column,
                "finite_count": int(finite_mask.sum()),
                "missing_count": int(original_values.isna().sum()),
                "non_numeric_count": invalid_count,
                "infinite_count": infinite_count,
                "negative_count": negative_count,
                "physically_invalid_negative_count": (
                    negative_count if column in NON_NEGATIVE_COLUMNS else None
                ),
                "minimum": finite_values.min() if len(finite_values) else np.nan,
                "q25": finite_values.quantile(0.25) if len(finite_values) else np.nan,
                "median": finite_values.median() if len(finite_values) else np.nan,
                "mean": finite_values.mean() if len(finite_values) else np.nan,
                "q75": finite_values.quantile(0.75) if len(finite_values) else np.nan,
                "maximum": finite_values.max() if len(finite_values) else np.nan,
                "standard_deviation": (
                    finite_values.std(ddof=1) if len(finite_values) > 1 else np.nan
                ),
            }
        )
    return pd.DataFrame.from_records(records)


def analyze_ai4i_dataframe(data: pd.DataFrame) -> AI4IAnalysis:
    """Calculate data quality, label, and point-wise feature statistics."""
    validate_analysis_columns(data)
    actual_columns = list(data.columns)
    expected_columns = list(AI4I_COLUMN_MAPPING)

    numeric_summary = calculate_numeric_summary(data)
    label_distribution = calculate_label_distribution(data, allow_invalid=True)
    valid_label_mask = data.loc[:, FAILURE_LABELS].apply(
        lambda column: pd.to_numeric(column, errors="coerce").isin((0, 1))
    ).all(axis=1)
    valid_label_rows = data.loc[valid_label_mask].copy()
    invalid_label_udis = data.loc[~valid_label_mask, "UDI"].tolist()

    combinations = calculate_failure_mode_combinations(
        valid_label_rows.loc[:, [*FAILURE_MODE_LABELS]]
    ) if len(valid_label_rows) else _empty_combinations()
    cooccurrence = (
        calculate_pairwise_cooccurrence(valid_label_rows)
        if len(valid_label_rows)
        else pd.DataFrame(0, index=FAILURE_MODE_LABELS, columns=FAILURE_MODE_LABELS)
    )
    pairwise_rates = (
        calculate_pairwise_rates(valid_label_rows)
        if len(valid_label_rows)
        else _empty_pairwise_rates()
    )
    consistency_counts, inconsistent_records = (
        check_machine_failure_consistency(valid_label_rows)
        if len(valid_label_rows)
        else (
            {
                "rows_analyzed": 0,
                "both_indicate_failure": 0,
                "both_indicate_no_failure": 0,
                "mode_positive_machine_failure_zero": 0,
                "machine_failure_one_no_mode": 0,
                "inconsistent_rows": 0,
            },
            pd.DataFrame(columns=["UDI", *FAILURE_LABELS, "mode_union"]),
        )
    )

    product_type_values = data["Type"].astype("string").str.strip()
    type_counts = _value_counts(product_type_values)
    product_ids = data["Product ID"].astype("string").str.strip()
    udi_numeric = pd.to_numeric(data["UDI"], errors="coerce")
    invalid_udi_mask = (
        udi_numeric.isna() | (udi_numeric % 1 != 0) | (udi_numeric <= 0)
    )
    duplicate_udi_mask = data["UDI"].notna() & data["UDI"].duplicated(keep=False)
    duplicate_product_id_mask = (
        data["Product ID"].notna()
        & data["Product ID"].duplicated(keep=False)
    )
    eligible_prefix = product_ids.notna() & product_type_values.notna()
    prefix_matches = (
        product_ids.loc[eligible_prefix].str[:1]
        == product_type_values.loc[eligible_prefix]
    )
    invalid_type_values = product_type_values[
        product_type_values.notna()
        & ~product_type_values.isin(("L", "M", "H"))
    ]

    derived_features = pd.DataFrame(index=data.index)
    air_temperature = pd.to_numeric(data["Air temperature [K]"], errors="coerce")
    process_temperature = pd.to_numeric(
        data["Process temperature [K]"], errors="coerce"
    )
    rotational_speed = pd.to_numeric(data["Rotational speed [rpm]"], errors="coerce")
    torque = pd.to_numeric(data["Torque [Nm]"], errors="coerce")
    tool_wear = pd.to_numeric(data["Tool wear [min]"], errors="coerce")
    derived_features["temperature_difference_k"] = (
        process_temperature - air_temperature
    )
    derived_features["estimated_mechanical_power_w"] = (
        torque * rotational_speed * 2 * np.pi / 60
    )
    derived_feature_summary = calculate_numeric_summary(
        derived_features,
        ("temperature_difference_k", "estimated_mechanical_power_w"),
    )

    feature_summary_by_failure = _summarize_features_by_failure(data)
    sensor_correlation = data.loc[:, SENSOR_FEATURES].apply(
        lambda column: pd.to_numeric(column, errors="coerce")
    ).corr()
    relationship_features = pd.concat(
        [
            derived_features,
            tool_wear.rename("Tool wear [min]"),
            torque.rename("Torque [Nm]"),
        ],
        axis=1,
    )
    pointwise_relationship_correlation = relationship_features.corr()
    failure_modes_by_type = _failure_modes_by_type(data, valid_label_rows)

    summary = {
        "dataset_structure": {
            "row_count": len(data),
            "column_count": len(actual_columns),
            "column_names": actual_columns,
            "expected_column_names": expected_columns,
            "missing_expected_columns": [
                column for column in expected_columns if column not in actual_columns
            ],
            "unexpected_source_columns": [
                column for column in actual_columns if column not in expected_columns
            ],
            "column_order_matches_expected": actual_columns == expected_columns,
            "dtypes": {column: str(data[column].dtype) for column in actual_columns},
            "memory_usage_bytes": int(data.memory_usage(deep=True).sum()),
            "missing_values_per_column": {
                column: int(data[column].isna().sum()) for column in actual_columns
            },
            "duplicate_rows": int(data.duplicated().sum()),
            "invalid_udi_records": int(invalid_udi_mask.sum()),
            "duplicate_udi_records": int(duplicate_udi_mask.sum()),
            "duplicate_udi_values": int(
                data.loc[duplicate_udi_mask, "UDI"].nunique(dropna=True)
            ),
            "unique_product_id_count": int(data["Product ID"].nunique(dropna=True)),
            "duplicate_product_id_records": int(
                duplicate_product_id_mask.sum()
            ),
            "type_value_counts": type_counts,
            "invalid_type_value_counts": _value_counts(invalid_type_values),
            "product_id_prefix_type_check": {
                "eligible_rows": int(eligible_prefix.sum()),
                "matching_rows": int(prefix_matches.sum()),
                "mismatching_rows": int((~prefix_matches).sum()),
            },
        },
        "numeric_summary": numeric_summary.to_dict(orient="records"),
        "derived_feature_summary": derived_feature_summary.to_dict(orient="records"),
        "label_distribution": label_distribution.to_dict(orient="records"),
        "label_quality": {
            "valid_rows_for_joint_label_analysis": len(valid_label_rows),
            "rows_with_missing_or_invalid_labels": len(data) - len(valid_label_rows),
            "udis_with_missing_or_invalid_labels": invalid_label_udis,
        },
        "failure_mode_count_distribution": _failure_count_distribution(
            valid_label_rows
        ),
        "failure_mode_combinations": combinations.to_dict(orient="records"),
        "failure_mode_cooccurrence_matrix": cooccurrence.to_dict(),
        "pairwise_cooccurrence": pairwise_rates.to_dict(orient="records"),
        "machine_failure_consistency": consistency_counts,
        "inconsistent_udis": inconsistent_records["UDI"].tolist(),
        "feature_summary_by_machine_failure": (
            feature_summary_by_failure.to_dict(orient="records")
        ),
        "sensor_feature_correlation": sensor_correlation.to_dict(),
        "pointwise_relationship_correlation": (
            pointwise_relationship_correlation.to_dict()
        ),
        "failure_modes_by_type": failure_modes_by_type.to_dict(orient="records"),
        "derived_feature_formulas": {
            "temperature_difference_k": (
                "Process temperature [K] - Air temperature [K]"
            ),
            "estimated_mechanical_power_w": (
                "Torque [Nm] * Rotational speed [rpm] * 2 * pi / 60"
            ),
        },
    }

    return AI4IAnalysis(
        summary=summary,
        label_distribution=label_distribution,
        failure_mode_combinations=combinations,
        failure_mode_cooccurrence=cooccurrence,
        pairwise_cooccurrence=pairwise_rates,
        inconsistent_records=inconsistent_records,
        numeric_summary=numeric_summary,
        derived_feature_summary=derived_feature_summary,
        feature_summary_by_failure=feature_summary_by_failure,
        sensor_correlation=sensor_correlation,
        pointwise_relationship_correlation=pointwise_relationship_correlation,
        failure_modes_by_type=failure_modes_by_type,
    )


def _summarize_features_by_failure(data: pd.DataFrame) -> pd.DataFrame:
    """Summarize each sensor feature separately by overall failure status."""
    records: list[dict[str, Any]] = []
    valid_machine_failure = pd.to_numeric(
        data["Machine failure"], errors="coerce"
    ).isin((0, 1))
    valid_data = data.loc[valid_machine_failure]
    for status in (0, 1):
        status_data = valid_data.loc[
            pd.to_numeric(valid_data["Machine failure"], errors="coerce").eq(status)
        ]
        for feature in SENSOR_FEATURES:
            values = pd.to_numeric(status_data[feature], errors="coerce")
            finite = values[np.isfinite(values.to_numpy(dtype=float, na_value=np.nan))]
            records.append(
                {
                    "machine_failure": status,
                    "feature": feature,
                    "count": len(finite),
                    "mean": finite.mean() if len(finite) else np.nan,
                    "median": finite.median() if len(finite) else np.nan,
                    "standard_deviation": (
                        finite.std(ddof=1) if len(finite) > 1 else np.nan
                    ),
                    "minimum": finite.min() if len(finite) else np.nan,
                    "q25": finite.quantile(0.25) if len(finite) else np.nan,
                    "q75": finite.quantile(0.75) if len(finite) else np.nan,
                    "maximum": finite.max() if len(finite) else np.nan,
                }
            )
    return pd.DataFrame.from_records(records)


def _failure_modes_by_type(
    data: pd.DataFrame, valid_label_rows: pd.DataFrame
) -> pd.DataFrame:
    """Summarize failure-mode positives and rates by product type."""
    rows: list[dict[str, Any]] = []
    types = data["Type"].astype("string").fillna("<missing>").unique()
    for product_type in sorted(types):
        type_mask = (
            data["Type"].astype("string").fillna("<missing>") == product_type
        )
        group = valid_label_rows.loc[type_mask.loc[valid_label_rows.index]]
        for label in FAILURE_MODE_LABELS:
            valid_count = len(group)
            positive_count = int(
                pd.to_numeric(group[label], errors="coerce").eq(1).sum()
            )
            rows.append(
                {
                    "product_type": product_type,
                    "label": label,
                    "row_count": valid_count,
                    "positive_count": positive_count,
                    "positive_rate": (
                        positive_count / valid_count if valid_count else np.nan
                    ),
                }
            )
    return pd.DataFrame.from_records(rows)


def _failure_count_distribution(valid_label_rows: pd.DataFrame) -> dict[str, int]:
    """Count valid rows by number of simultaneous failure-mode indicators."""
    if not len(valid_label_rows):
        return {
            "no_failure_mode": 0,
            "exactly_one": 0,
            "exactly_two": 0,
            "three_or_more": 0,
        }
    counts = valid_label_rows.loc[:, FAILURE_MODE_LABELS].astype(int).sum(axis=1)
    return {
        "no_failure_mode": int(counts.eq(0).sum()),
        "exactly_one": int(counts.eq(1).sum()),
        "exactly_two": int(counts.eq(2).sum()),
        "three_or_more": int(counts.ge(3).sum()),
    }


def _value_counts(values: pd.Series) -> list[dict[str, Any]]:
    """Return stable JSON-compatible category counts, retaining missing values."""
    counts = values.value_counts(dropna=False)
    return [
        {
            "value": "<missing>" if pd.isna(value) else str(value),
            "count": int(count),
        }
        for value, count in counts.items()
    ]


def _empty_combinations() -> pd.DataFrame:
    return pd.DataFrame(
        columns=["bit_pattern", "combination", "mode_count", "row_count", "row_rate"]
    )


def _empty_pairwise_rates() -> pd.DataFrame:
    return pd.DataFrame(
        columns=[
            "label_a",
            "label_b",
            "both_positive_count",
            "p_b_given_a",
            "p_a_given_b",
        ]
    )
