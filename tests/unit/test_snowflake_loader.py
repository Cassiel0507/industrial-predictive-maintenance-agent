"""Offline tests for explicit Snowflake loading behavior."""

from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from industrial_maintenance.config import SnowflakeSettings
from industrial_maintenance.services.snowflake import (
    RAW_SENSOR_TABLE,
    SnowflakeLoadError,
    load_ai4i_csv_to_snowflake,
)

FIXTURE_PATH = (
    Path(__file__).parents[1] / "fixtures" / "ai4i_synthetic_sample.csv"
)


class MockConnection:
    def __init__(self) -> None:
        self.closed = False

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
    assert writer_calls[0]["auto_create_table"] is False
    assert writer_calls[0]["overwrite"] is False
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
