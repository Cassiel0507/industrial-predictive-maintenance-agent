"""Deterministic unit tests for AI4I profiling and label analysis."""

import pandas as pd
import pytest

from industrial_maintenance.data.analysis import (
    AnalysisInputError,
    analyze_ai4i_dataframe,
    calculate_failure_mode_combinations,
    calculate_label_distribution,
    calculate_numeric_summary,
    calculate_pairwise_cooccurrence,
    calculate_pairwise_rates,
    check_machine_failure_consistency,
    validate_analysis_columns,
)


@pytest.fixture
def analysis_data() -> pd.DataFrame:
    """Provide a small in-memory dataset with co-occurrence and one conflict."""
    return pd.DataFrame(
        {
            "UDI": [101, 102, 103, 104],
            "Product ID": ["L1001", "M1002", "H1003", "L1004"],
            "Type": ["L", "M", "H", "L"],
            "Air temperature [K]": [297.0, 298.0, 299.0, 300.0],
            "Process temperature [K]": [307.0, 308.0, 309.0, 310.0],
            "Rotational speed [rpm]": [1500, 1510, 1520, 1530],
            "Torque [Nm]": [40.0, 41.0, 42.0, 43.0],
            "Tool wear [min]": [1, 2, 3, 4],
            "Machine failure": [0, 1, 1, 1],
            "TWF": [0, 1, 1, 0],
            "HDF": [0, 0, 1, 0],
            "PWF": [0, 0, 0, 0],
            "OSF": [0, 0, 0, 0],
            "RNF": [0, 0, 0, 0],
        }
    )


def test_label_distribution_counts_zeros_ones_and_rates(
    analysis_data: pd.DataFrame,
) -> None:
    distribution = calculate_label_distribution(analysis_data).set_index("label")

    assert distribution.loc["Machine failure", "zero_count"] == 1
    assert distribution.loc["Machine failure", "one_count"] == 3
    assert distribution.loc["TWF", "positive_rate"] == 0.5


def test_failure_mode_combinations_keep_no_mode_and_overlapping_labels(
    analysis_data: pd.DataFrame,
) -> None:
    combinations = calculate_failure_mode_combinations(analysis_data)
    by_pattern = combinations.set_index("bit_pattern")

    assert by_pattern.loc["00000", "row_count"] == 2
    assert by_pattern.loc["10000", "row_count"] == 1
    assert by_pattern.loc["11000", "row_count"] == 1
    assert combinations["row_count"].sum() == len(analysis_data)


def test_pairwise_cooccurrence_and_directional_rates(
    analysis_data: pd.DataFrame,
) -> None:
    matrix = calculate_pairwise_cooccurrence(analysis_data)
    rates = calculate_pairwise_rates(analysis_data).set_index(["label_a", "label_b"])

    assert matrix.loc["TWF", "HDF"] == 1
    assert matrix.loc["TWF", "TWF"] == 2
    assert rates.loc[("TWF", "HDF"), "p_b_given_a"] == 0.5
    assert rates.loc[("TWF", "HDF"), "p_a_given_b"] == 1.0


def test_machine_failure_consistency_returns_inconsistent_udi(
    analysis_data: pd.DataFrame,
) -> None:
    counts, records = check_machine_failure_consistency(analysis_data)

    assert counts["both_indicate_failure"] == 2
    assert counts["both_indicate_no_failure"] == 1
    assert counts["machine_failure_one_no_mode"] == 1
    assert records["UDI"].tolist() == [104]


def test_numeric_summary_calculates_quartiles_and_invalid_counts(
    analysis_data: pd.DataFrame,
) -> None:
    summary = calculate_numeric_summary(
        analysis_data, ("Air temperature [K]",)
    ).iloc[0]

    assert summary["mean"] == 298.5
    assert summary["median"] == 298.5
    assert summary["q25"] == 297.75
    assert summary["q75"] == 299.25
    assert summary["non_numeric_count"] == 0


def test_missing_required_column_is_reported(analysis_data: pd.DataFrame) -> None:
    with pytest.raises(AnalysisInputError, match="Missing required columns: TWF"):
        validate_analysis_columns(analysis_data.drop(columns=["TWF"]))


def test_invalid_binary_label_is_reported(analysis_data: pd.DataFrame) -> None:
    analysis_data.loc[0, "RNF"] = 2

    with pytest.raises(AnalysisInputError, match="RNF: 1 invalid"):
        calculate_label_distribution(analysis_data)

    distribution = calculate_label_distribution(analysis_data, allow_invalid=True)
    rnf = distribution.set_index("label").loc["RNF"]
    assert rnf["invalid_count"] == 1
    assert rnf["valid_count"] == 3


def test_dataframe_analysis_uses_pointwise_mart_feature_formulas(
    analysis_data: pd.DataFrame,
) -> None:
    analysis = analyze_ai4i_dataframe(analysis_data)
    derived = analysis.derived_feature_summary.set_index("column")

    assert derived.loc["temperature_difference_k", "mean"] == 10.0
    assert derived.loc["estimated_mechanical_power_w", "finite_count"] == 4
    assert analysis.summary["machine_failure_consistency"]["inconsistent_rows"] == 1
