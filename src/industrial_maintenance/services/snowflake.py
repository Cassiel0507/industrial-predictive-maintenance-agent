"""Explicit Snowflake loading entry point for validated AI4I CSV data."""

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from industrial_maintenance.config import SnowflakeSettings
from industrial_maintenance.data.ingestion import load_ai4i_csv

logger = logging.getLogger(__name__)

RAW_SENSOR_TABLE = "RAW_SENSOR_DATA"


class SnowflakeConnection(Protocol):
    """Minimal connection contract needed by the loader."""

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
        success, _chunk_count, loaded_row_count, _output = pandas_writer(
            connection,
            validated_data,
            table_name=RAW_SENSOR_TABLE,
            database=settings.database,
            schema=settings.schema,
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
