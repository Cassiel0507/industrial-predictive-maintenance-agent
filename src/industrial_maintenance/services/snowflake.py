"""Explicit Snowflake loading entry point for validated AI4I CSV data."""

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

import pandas as pd

from industrial_maintenance.config import SnowflakeSettings
from industrial_maintenance.data.ingestion import load_ai4i_csv
from industrial_maintenance.ml.dataset import FEATURE_NAMES, TARGET_NAME

logger = logging.getLogger(__name__)

RAW_SENSOR_TABLE = "RAW_SENSOR_DATA"
MART_SCHEMA = "MART"
MART_SENSOR_TABLE = "MART_MACHINE_FEATURES"


class SnowflakeCursor(Protocol):
    """Minimal cursor contract used by Snowflake reads."""

    def execute(self, command: str) -> "SnowflakeCursor": ...

    def fetchall(self) -> list[tuple[object, ...]]: ...

    def close(self) -> None: ...


class SnowflakeConnection(Protocol):
    """Minimal connection contract needed by the Snowflake adapter."""

    def cursor(self) -> SnowflakeCursor: ...

    def close(self) -> None: ...


ConnectionFactory = Callable[..., SnowflakeConnection]
PandasWriter = Callable[..., tuple[bool, int, int, object]]


class SnowflakeLoadError(RuntimeError):
    """Report a failed or incomplete Snowflake bulk load."""


def load_ai4i_csv_to_snowflake(
    csv_path: str | Path,
    settings: SnowflakeSettings,
    *,
    connection_factory: ConnectionFactory | None = None,
    pandas_writer: PandasWriter | None = None,
) -> int:
    """Validate a CSV and append it to the existing RAW_SENSOR_DATA table.

    The Snowflake connector is imported only when this function is explicitly
    called. The target table must already exist with the documented schema.
    The UDI preflight prevents ordinary repeat loads but is not a concurrency lock.
    """
    validated_data = load_ai4i_csv(csv_path)
    if connection_factory is None or pandas_writer is None:
        try:
            from snowflake.connector import connect
            from snowflake.connector.pandas_tools import write_pandas
        except ImportError as error:
            raise RuntimeError(
                "Snowflake loading requires the optional 'warehouse' dependencies."
            ) from error
        connection_factory = connection_factory or connect
        pandas_writer = pandas_writer or write_pandas

    connection = connection_factory(**settings.connection_parameters())
    try:
        cursor = connection.cursor()
        try:
            cursor.execute(f"SELECT DISTINCT UDI FROM {RAW_SENSOR_TABLE}")
            existing_udis = {
                int(row[0]) for row in cursor.fetchall() if row[0] is not None
            }
        finally:
            cursor.close()

        input_udis = set(validated_data["udi"].astype(int))
        overlapping_udis = sorted(input_udis.intersection(existing_udis))
        if overlapping_udis:
            examples = ", ".join(str(udi) for udi in overlapping_udis[:5])
            raise SnowflakeLoadError(
                f"Refusing to append {RAW_SENSOR_TABLE}: "
                f"{len(overlapping_udis)} input UDI value(s) already exist "
                f"(for example: {examples}). No rows were written."
            )

        success, _chunk_count, loaded_row_count, _output = pandas_writer(
            connection,
            validated_data,
            table_name=RAW_SENSOR_TABLE,
            database=settings.database,
            schema=settings.schema_name,
            auto_create_table=False,
            overwrite=False,
            quote_identifiers=False,
        )
        if not success:
            raise SnowflakeLoadError(
                f"Snowflake reported failure loading {RAW_SENSOR_TABLE}."
            )
        if loaded_row_count != len(validated_data):
            raise SnowflakeLoadError(
                f"Snowflake reported {loaded_row_count} loaded rows; "
                f"{len(validated_data)} rows were submitted."
            )
    finally:
        connection.close()

    logger.info(
        "Appended %d validated rows to Snowflake table %s",
        loaded_row_count,
        RAW_SENSOR_TABLE,
    )
    return loaded_row_count


def load_mart_machine_features(
    settings: SnowflakeSettings,
    *,
    connection_factory: ConnectionFactory | None = None,
) -> pd.DataFrame:
    """Read ordered feature and target values from the dbt MART relation."""
    if connection_factory is None:
        try:
            from snowflake.connector import connect
        except ImportError as error:
            raise RuntimeError(
                "Snowflake reads require the optional 'warehouse' dependencies."
            ) from error
        connection_factory = connect

    connection_parameters = settings.connection_parameters()
    connection_parameters["schema"] = MART_SCHEMA
    connection = connection_factory(**connection_parameters)
    try:
        cursor = connection.cursor()
        try:
            selected_columns = ("UDI", *FEATURE_NAMES, "machine_failure")
            query = (
                f"SELECT {', '.join(selected_columns)} "
                f"FROM {MART_SENSOR_TABLE} ORDER BY UDI"
            )
            cursor.execute(query)
            rows = cursor.fetchall()
        finally:
            cursor.close()
    finally:
        connection.close()

    frame_columns = ("udi", *FEATURE_NAMES, TARGET_NAME)
    data = pd.DataFrame.from_records(rows, columns=frame_columns)
    data = data.sort_values("udi", kind="stable").reset_index(drop=True)
    logger.info(
        "Read %d ordered training rows from %s.%s",
        len(data),
        MART_SCHEMA,
        MART_SENSOR_TABLE,
    )
    return data
