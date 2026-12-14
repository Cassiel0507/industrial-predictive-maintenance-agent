"""Offline tests for AI4I CSV ingestion and validation."""

from pathlib import Path

import pandas as pd
import pytest

from industrial_maintenance.data.ingestion import (
    AI4I_COLUMN_MAPPING,
    DataValidationError,
    load_ai4i_csv,
    validate_ai4i_dataframe,
)

FIXTURE_PATH = (
    Path(__file__).parents[1] / "fixtures" / "ai4i_synthetic_sample.csv"
)


def test_load_ai4i_csv_maps_columns_and_preserves_cooccurring_labels() -> None:
    data = load_ai4i_csv(FIXTURE_PATH)

    assert len(data) == 3
    assert data.columns.tolist() == list(AI4I_COLUMN_MAPPING.values())
    assert data.loc[1, ["machine_failure", "twf", "pwf"]].tolist() == [1, 1, 1]
    assert data["udi"].is_unique


def test_validation_rejects_missing_required_columns() -> None:
    source_data = pd.read_csv(FIXTURE_PATH).drop(columns=["Torque [Nm]"])

    with pytest.raises(DataValidationError, match="Missing required columns: Torque"):
        validate_ai4i_dataframe(source_data)


def test_validation_rejects_unrecognized_columns_instead_of_dropping_them() -> None:
    source_data = pd.read_csv(FIXTURE_PATH)
    source_data["Unexpected source field"] = "retain-me"

    with pytest.raises(DataValidationError, match="Unrecognized columns"):
        validate_ai4i_dataframe(source_data)


def test_validation_reports_invalid_numeric_values() -> None:
    source_data = pd.read_csv(FIXTURE_PATH)
    source_data["Torque [Nm]"] = source_data["Torque [Nm]"].astype("object")
    source_data.loc[0, "Torque [Nm]"] = "not-a-number"

    with pytest.raises(DataValidationError, match="torque_nm contains non-numeric"):
        validate_ai4i_dataframe(source_data)


def test_validation_reports_duplicate_udi_values() -> None:
    source_data = pd.read_csv(FIXTURE_PATH)
    source_data.loc[1, "UDI"] = source_data.loc[0, "UDI"]

    with pytest.raises(DataValidationError, match="udi values must be unique"):
        validate_ai4i_dataframe(source_data)


def test_validation_reports_null_sensors_and_non_binary_targets() -> None:
    source_data = pd.read_csv(FIXTURE_PATH)
    source_data.loc[0, "Air temperature [K]"] = None
    source_data.loc[1, "TWF"] = 2

    with pytest.raises(DataValidationError) as error:
        validate_ai4i_dataframe(source_data)

    assert "air_temperature_k is required" in str(error.value)
    assert "twf must be binary" in str(error.value)


def test_validation_rejects_empty_dataset() -> None:
    source_data = pd.read_csv(FIXTURE_PATH).iloc[0:0]

    with pytest.raises(DataValidationError, match="no data rows"):
        validate_ai4i_dataframe(source_data)
