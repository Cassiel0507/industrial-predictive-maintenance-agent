"""Opt-in smoke test for an explicitly configured Snowflake account."""

import os

import pytest

from industrial_maintenance.config import SnowflakeSettings

pytestmark = pytest.mark.integration


@pytest.mark.skipif(
    os.getenv("RUN_SNOWFLAKE_INTEGRATION_TESTS", "").lower() != "true",
    reason="Set RUN_SNOWFLAKE_INTEGRATION_TESTS=true to enable live Snowflake tests.",
)
def test_snowflake_connection() -> None:
    """Verify credentials with a read-only query; create no cloud resources."""
    from snowflake.connector import connect

    settings = SnowflakeSettings.from_environment()
    connection = connect(**settings.connection_parameters())
    try:
        cursor = connection.cursor()
        try:
            cursor.execute("SELECT CURRENT_VERSION()")
            assert cursor.fetchone() is not None
        finally:
            cursor.close()
    finally:
        connection.close()
