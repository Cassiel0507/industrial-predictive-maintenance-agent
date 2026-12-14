"""Opt-in, read-only parity checks for the Snowflake/dbt training layers."""

import math
import os
from pathlib import Path
from typing import Protocol

import numpy as np
import pandas as pd
import pytest

from industrial_maintenance.config import SnowflakeSettings
from industrial_maintenance.data.ingestion import (
    AI4I_COLUMN_MAPPING,
    validate_ai4i_dataframe,
)
from industrial_maintenance.ml.dataset import FEATURE_NAMES

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LOCAL_CSV = PROJECT_ROOT / "data" / "raw" / "ai4i2020.csv"
DATABASE_NAME = "INDUSTRIAL_MAINTENANCE"
SOURCE_COLUMNS = tuple(AI4I_COLUMN_MAPPING.values())
MART_COLUMNS = ("udi", *FEATURE_NAMES, "machine_failure")
NUMERIC_SOURCE_COLUMNS = set(SOURCE_COLUMNS) - {"product_id", "product_type"}
DERIVED_FEATURE_ATOL = 1e-8


class ReadOnlyCursor(Protocol):
    """Cursor methods used by the read-only warehouse parity test."""

    def execute(self, command: str) -> object: ...

    def fetchall(self) -> list[tuple[object, ...]]: ...

    def close(self) -> None: ...


@pytest.mark.integration
@pytest.mark.skipif(
    os.getenv("RUN_SNOWFLAKE_INTEGRATION_TESTS", "").lower() != "true",
    reason="Set RUN_SNOWFLAKE_INTEGRATION_TESTS=true to enable live Snowflake tests.",
)
def test_snowflake_training_layers_match_local_ai4i_csv() -> None:
    """Compare local AI4I values with RAW, STAGING, and MART without writing."""
    settings = SnowflakeSettings.from_environment()
    assert settings.database.upper() == DATABASE_NAME
    assert settings.schema_name.upper() == "RAW"
    local_data = _read_local_csv(LOCAL_CSV)

    from snowflake.connector import connect

    connection = connect(**settings.connection_parameters())
    try:
        cursor = connection.cursor()
        try:
            raw_data = _read_relation(
                cursor,
                "RAW",
                "RAW_SENSOR_DATA",
                tuple(column.upper() for column in SOURCE_COLUMNS),
                SOURCE_COLUMNS,
            )
            staging_data = _read_relation(
                cursor,
                "STAGING",
                "STG_SENSOR_CLEANED",
                tuple(column.upper() for column in SOURCE_COLUMNS),
                SOURCE_COLUMNS,
            )
            mart_data = _read_relation(
                cursor,
                "MART",
                "MART_MACHINE_FEATURES",
                (
                    "UDI",
                    *FEATURE_NAMES,
                    "machine_failure",
                ),
                MART_COLUMNS,
            )
        finally:
            cursor.close()
    finally:
        connection.close()

    layers = {
        "local CSV": local_data,
        "RAW": raw_data,
        "STAGING": staging_data,
        "MART": mart_data,
    }
    _assert_row_identity_and_target_counts(local_data, layers)
    _assert_source_values_match(local_data, raw_data)
    _assert_source_values_match(local_data, staging_data)
    _assert_mart_values_match_local(local_data, mart_data)


def _read_local_csv(path: Path) -> pd.DataFrame:
    source_data = pd.read_csv(
        path, dtype={"Product ID": "string", "Type": "string"}
    )
    return validate_ai4i_dataframe(source_data)


def test_local_csv_preserves_udi_for_order_independent_comparison() -> None:
    fixture_path = PROJECT_ROOT / "tests" / "fixtures" / "ai4i_synthetic_sample.csv"
    local_data = _read_local_csv(fixture_path)
    assert tuple(local_data.columns) == SOURCE_COLUMNS
    assert local_data["udi"].tolist() == [900001, 900002, 900003]

    warehouse_data = local_data.iloc[::-1].reset_index(drop=True)
    _assert_row_identity_and_target_counts(
        local_data, {"local CSV": local_data, "RAW": warehouse_data}
    )
    _assert_source_values_match(local_data, warehouse_data)


def _read_relation(
    cursor: ReadOnlyCursor,
    schema: str,
    relation: str,
    selected_columns: tuple[str, ...],
    frame_columns: tuple[str, ...],
) -> pd.DataFrame:
    query = (
        f"SELECT {', '.join(selected_columns)} "
        f"FROM {DATABASE_NAME}.{schema}.{relation} ORDER BY UDI"
    )
    cursor.execute(query)
    return pd.DataFrame.from_records(cursor.fetchall(), columns=frame_columns)


def _assert_row_identity_and_target_counts(
    local_data: pd.DataFrame,
    layers: dict[str, pd.DataFrame],
) -> None:
    expected_udis = set(local_data["udi"].astype(int))
    expected_target_counts = (
        local_data["machine_failure"]
        .astype(int)
        .value_counts()
        .reindex((0, 1), fill_value=0)
        .to_dict()
    )

    for layer_name, layer_data in layers.items():
        assert len(layer_data) == len(local_data), layer_name
        assert layer_data["udi"].notna().all(), layer_name
        assert layer_data["udi"].nunique(dropna=True) == len(local_data), layer_name
        assert layer_data["udi"].is_unique, layer_name
        assert set(layer_data["udi"].astype(int)) == expected_udis, layer_name
        actual_target_counts = (
            layer_data["machine_failure"]
            .astype(int)
            .value_counts()
            .reindex((0, 1), fill_value=0)
            .to_dict()
        )
        assert actual_target_counts == expected_target_counts, layer_name


def _assert_source_values_match(
    local_data: pd.DataFrame,
    warehouse_data: pd.DataFrame,
) -> None:
    expected = local_data.set_index("udi").sort_index()
    actual = warehouse_data.set_index("udi").sort_index()
    assert expected.index.equals(actual.index)

    for column in SOURCE_COLUMNS:
        if column == "udi":
            continue
        if column in NUMERIC_SOURCE_COLUMNS:
            np.testing.assert_allclose(
                pd.to_numeric(actual[column]).to_numpy(dtype=float),
                pd.to_numeric(expected[column]).to_numpy(dtype=float),
                rtol=0.0,
                atol=1e-9,
                err_msg=f"Mismatch in {column}",
            )
        else:
            assert actual[column].astype(str).tolist() == expected[
                column
            ].astype(str).tolist()


def _assert_mart_values_match_local(
    local_data: pd.DataFrame,
    mart_data: pd.DataFrame,
) -> None:
    expected = local_data.set_index("udi").sort_index()
    actual = mart_data.set_index("udi").sort_index()
    assert expected.index.equals(actual.index)

    base_feature_columns = (
        "product_type",
        "air_temperature_k",
        "process_temperature_k",
        "rotational_speed_rpm",
        "torque_nm",
        "tool_wear_min",
        "machine_failure",
    )
    for column in base_feature_columns:
        if column == "product_type":
            assert actual[column].astype(str).tolist() == expected[
                column
            ].astype(str).tolist()
        else:
            np.testing.assert_allclose(
                pd.to_numeric(actual[column]).to_numpy(dtype=float),
                pd.to_numeric(expected[column]).to_numpy(dtype=float),
                rtol=0.0,
                atol=1e-9,
                err_msg=f"Mismatch in MART base feature {column}",
            )

    expected_temperature_difference = (
        expected["process_temperature_k"] - expected["air_temperature_k"]
    )
    expected_mechanical_power = (
        expected["torque_nm"]
        * expected["rotational_speed_rpm"]
        * 2
        * math.pi
        / 60
    )
    np.testing.assert_allclose(
        actual["temperature_difference_k"].to_numpy(dtype=float),
        expected_temperature_difference.to_numpy(dtype=float),
        rtol=0.0,
        atol=1e-9,
        err_msg="Mismatch in MART temperature_difference_k",
    )
    np.testing.assert_allclose(
        actual["estimated_mechanical_power_w"].to_numpy(dtype=float),
        expected_mechanical_power.to_numpy(dtype=float),
        rtol=0.0,
        # Snowflake DOUBLE and Python float may differ by a few ULPs.
        atol=DERIVED_FEATURE_ATOL,
        err_msg="Mismatch in MART estimated_mechanical_power_w",
    )
