"""Offline tests for explicit Snowflake loading behavior."""

from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from industrial_maintenance.config import SnowflakeSettings
from industrial_maintenance.ml.dataset import FEATURE_NAMES, TARGET_NAME
from industrial_maintenance.services.snowflake import (
    MART_SENSOR_TABLE,
    RAW_SENSOR_TABLE,
    SnowflakeLoadError,
    load_ai4i_csv_to_snowflake,
    load_mart_machine_features,
)

FIXTURE_PATH = (
    Path(__file__).parents[1] / "fixtures" / "ai4i_synthetic_sample.csv"
)


class MockCursor:
    def __init__(self, rows: list[tuple[object, ...]]) -> None:
        self.rows = rows
        self.queries: list[str] = []
        self.closed = False

    def execute(self, command: str) -> "MockCursor":
        self.queries.append(command)
        return self

    def fetchall(self) -> list[tuple[object, ...]]:
        return self.rows

    def close(self) -> None:
        self.closed = True


class MockConnection:
    def __init__(self, rows: list[tuple[object, ...]] | None = None) -> None:
        self.closed = False
        self.mock_cursor = MockCursor(rows or [])

    def cursor(self) -> MockCursor:
        return self.mock_cursor

    def close(self) -> None:
        self.closed = True


def _settings() -> SnowflakeSettings:
    return SnowflakeSettings(
        account="account",
        user="user",
        password="not-a-real-password",
        database="maintenance",
        schema="raw",
        warehouse="compute",
    )


def test_loader_calls_snowflake_only_when_explicitly_invoked() -> None:
    connection = MockConnection()
    connection_calls: list[dict[str, str]] = []
    writer_calls: list[dict[str, Any]] = []

    def connect(**parameters: str) -> MockConnection:
        connection_calls.append(parameters)
        return connection

    def write_pandas(
        _connection: MockConnection,
        data: pd.DataFrame,
        **options: Any,
    ) -> tuple[bool, int, int, list[Any]]:
        writer_calls.append({"data": data, **options})
        return True, 1, len(data), []

    loaded_rows = load_ai4i_csv_to_snowflake(
        FIXTURE_PATH,
        _settings(),
        connection_factory=connect,
        pandas_writer=write_pandas,
    )

    assert loaded_rows == 3
    assert connection_calls[0]["account"] == "account"
    assert writer_calls[0]["table_name"] == RAW_SENSOR_TABLE
    assert writer_calls[0]["schema"] == "raw"
    assert writer_calls[0]["auto_create_table"] is False
    assert writer_calls[0]["overwrite"] is False
    assert connection.mock_cursor.closed
    assert connection.closed


def test_loader_rejects_duplicate_udi_before_writing_and_closes_connection() -> None:
    existing_udi = int(pd.read_csv(FIXTURE_PATH).iloc[0]["UDI"])
    connection = MockConnection([(existing_udi,)])
    writer_calls: list[pd.DataFrame] = []

    def write_pandas(
        _connection: MockConnection,
        data: pd.DataFrame,
        **_options: Any,
    ) -> tuple[bool, int, int, list[Any]]:
        writer_calls.append(data)
        return True, 1, len(data), []

    with pytest.raises(SnowflakeLoadError, match="No rows were written"):
        load_ai4i_csv_to_snowflake(
            FIXTURE_PATH,
            _settings(),
            connection_factory=lambda **_parameters: connection,
            pandas_writer=write_pandas,
        )

    assert writer_calls == []
    assert connection.mock_cursor.closed
    assert connection.closed


def test_loader_surfaces_failed_load_and_closes_connection() -> None:
    connection = MockConnection()

    def write_pandas(
        _connection: MockConnection,
        _data: pd.DataFrame,
        **_options: Any,
    ) -> tuple[bool, int, int, list[Any]]:
        return False, 0, 0, []

    with pytest.raises(SnowflakeLoadError, match="reported failure"):
        load_ai4i_csv_to_snowflake(
            FIXTURE_PATH,
            _settings(),
            connection_factory=lambda **_parameters: connection,
            pandas_writer=write_pandas,
        )

    assert connection.closed


def test_mart_reader_selects_contract_columns_and_orders_by_udi() -> None:
    rows = [
        (2, "M", 299.0, 309.0, 1500, 42.0, 12, 10.0, 6597.3446, 1),
        (1, "L", 298.0, 308.0, 1400, 40.0, 10, 10.0, 5864.3063, 0),
    ]
    connection = MockConnection(rows)
    connection_calls: list[dict[str, str]] = []

    def connect(**parameters: str) -> MockConnection:
        connection_calls.append(parameters)
        return connection

    data = load_mart_machine_features(_settings(), connection_factory=connect)

    assert data.columns.tolist() == ["udi", *FEATURE_NAMES, TARGET_NAME]
    assert data["udi"].tolist() == [1, 2]
    query = connection.mock_cursor.queries[0]
    assert query.startswith(
        f"SELECT UDI, {', '.join(FEATURE_NAMES)}, machine_failure "
        f"FROM {MART_SENSOR_TABLE}"
    )
    assert query.endswith("ORDER BY UDI")
    assert connection_calls[0]["schema"] == "MART"
    assert connection.mock_cursor.closed
    assert connection.closed
