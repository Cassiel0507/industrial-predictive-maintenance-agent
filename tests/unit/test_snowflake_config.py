"""Offline tests for Snowflake configuration validation."""

import pytest
from pydantic import ValidationError

from industrial_maintenance.config import SnowflakeSettings


def test_snowflake_settings_require_account_and_authentication() -> None:
    with pytest.raises(ValidationError):
        SnowflakeSettings.from_environment({})


def test_snowflake_settings_support_password_authentication() -> None:
    settings = SnowflakeSettings.from_environment(
        {
            "SNOWFLAKE_ACCOUNT": "account",
            "SNOWFLAKE_USER": "user",
            "SNOWFLAKE_PASSWORD": "not-a-real-password",
            "SNOWFLAKE_DATABASE": "maintenance",
            "SNOWFLAKE_SCHEMA": "raw",
            "SNOWFLAKE_WAREHOUSE": "compute",
        }
    )

    assert settings.connection_parameters() == {
        "account": "account",
        "user": "user",
        "password": "not-a-real-password",
        "database": "maintenance",
        "schema": "raw",
        "warehouse": "compute",
    }
    assert "not-a-real-password" not in repr(settings)


def test_snowflake_settings_support_non_password_authentication() -> None:
    settings = SnowflakeSettings.from_environment(
        {
            "SNOWFLAKE_ACCOUNT": "account",
            "SNOWFLAKE_USER": "user",
            "SNOWFLAKE_AUTHENTICATOR": "externalbrowser",
            "SNOWFLAKE_DATABASE": "maintenance",
            "SNOWFLAKE_SCHEMA": "raw",
            "SNOWFLAKE_WAREHOUSE": "compute",
        }
    )

    assert settings.connection_parameters()["authenticator"] == "externalbrowser"
    assert "password" not in settings.connection_parameters()
