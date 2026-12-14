"""Validated, provider-neutral application configuration."""

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    field_validator,
    model_validator,
)

_PROJECT_ROOT = Path(__file__).resolve().parents[2]


class ApplicationSettings(BaseModel):
    """Validate application-level runtime settings."""

    model_config = ConfigDict(extra="forbid")

    environment: Literal["local", "test", "production"] = "local"
    sop_retrieval_backend: Literal["mock", "azure"] = "mock"
    work_order_llm_backend: Literal["mock", "azure_foundry"] = "mock"

    @classmethod
    def from_environment(
        cls, environ: Mapping[str, str] | None = None
    ) -> "ApplicationSettings":
        """Load application mode from the project .env and process environment."""
        if environ is None:
            from dotenv import dotenv_values

            values = {
                name: value
                for name, value in dotenv_values(_PROJECT_ROOT / ".env").items()
                if value is not None
            }
            values.update(os.environ)
        else:
            values = environ

        return cls.model_validate(
            {
                "environment": values.get("APP_ENV", "local").strip() or "local",
                "sop_retrieval_backend": (
                    values.get("SOP_RETRIEVAL_BACKEND", "mock").strip() or "mock"
                ),
                "work_order_llm_backend": (
                    values.get("WORK_ORDER_LLM_BACKEND", "mock").strip() or "mock"
                ),
            }
        )


class SnowflakeSettings(BaseModel):
    """Validate Snowflake connection settings without opening a connection."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    account: str = Field(min_length=1)
    user: str = Field(min_length=1)
    password: SecretStr | None = None
    authenticator: str | None = None
    role: str | None = None
    warehouse: str = Field(min_length=1)
    database: str = Field(min_length=1)
    schema_name: str = Field(alias="schema", min_length=1)

    @model_validator(mode="after")
    def require_authentication_method(self) -> "SnowflakeSettings":
        """Require either password authentication or an authenticator."""
        if self.password is None and not self.authenticator:
            raise ValueError("Set SNOWFLAKE_PASSWORD or SNOWFLAKE_AUTHENTICATOR.")
        return self

    @classmethod
    def from_environment(
        cls, environ: Mapping[str, str] | None = None
    ) -> "SnowflakeSettings":
        """Build settings from Snowflake environment variables without connecting."""
        values = os.environ if environ is None else environ
        environment_names = {
            "account": "SNOWFLAKE_ACCOUNT",
            "user": "SNOWFLAKE_USER",
            "password": "SNOWFLAKE_PASSWORD",
            "authenticator": "SNOWFLAKE_AUTHENTICATOR",
            "role": "SNOWFLAKE_ROLE",
            "warehouse": "SNOWFLAKE_WAREHOUSE",
            "database": "SNOWFLAKE_DATABASE",
            "schema": "SNOWFLAKE_SCHEMA",
        }
        settings_values = {
            field: value
            for field, environment_name in environment_names.items()
            if (value := values.get(environment_name, "").strip())
        }
        return cls.model_validate(settings_values)

    def connection_parameters(self) -> dict[str, str]:
        """Return connector keyword arguments without exposing secret values."""
        parameters = {
            "account": self.account,
            "user": self.user,
            "database": self.database,
            "schema": self.schema_name,
        }
        for field in ("authenticator", "role", "warehouse"):
            value = getattr(self, field)
            if value:
                parameters[field] = value
        if self.password is not None:
            parameters["password"] = self.password.get_secret_value()
        return parameters


class AzureSearchSettings(BaseModel):
    """Optional Azure AI Search and Azure OpenAI vectorizer settings.

    All cloud-specific values remain optional so local parsing, chunking, and
    offline tests do not require Azure configuration.
    """

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
    )

    azure_ai_search_endpoint: str | None = Field(default=None, min_length=1)
    azure_ai_search_index_name: str | None = Field(default=None, min_length=1)
    azure_ai_search_api_key: SecretStr | None = Field(default=None, min_length=1)
    azure_openai_endpoint: str | None = Field(default=None, min_length=1)
    azure_openai_api_key: SecretStr | None = Field(default=None, min_length=1)
    azure_openai_embedding_model: Literal["text-embedding-3-small"] = (
        "text-embedding-3-small"
    )
    azure_openai_embedding_deployment: str | None = Field(
        default=None,
        min_length=1,
    )
    azure_openai_embedding_dimensions: int = Field(default=1536, gt=0, le=1536)
    azure_storage_connection_string: SecretStr | None = Field(
        default=None,
        min_length=1,
    )

    @field_validator("azure_ai_search_endpoint", "azure_openai_endpoint")
    @classmethod
    def require_https_endpoint(cls, value: str | None) -> str | None:
        """Validate configured service URLs without making a network request."""
        if value is None:
            return None
        parsed = urlsplit(value)
        if (
            parsed.scheme != "https"
            or not parsed.netloc
            or parsed.username is not None
            or parsed.password is not None
        ):
            raise ValueError(
                "must be an HTTPS endpoint URL without embedded credentials"
            )
        return value

    @classmethod
    def from_environment(
        cls, environ: Mapping[str, str] | None = None
    ) -> "AzureSearchSettings":
        """Build optional service settings from environment and project .env."""
        if environ is None:
            from dotenv import dotenv_values

            values = {
                name: value
                for name, value in dotenv_values(_PROJECT_ROOT / ".env").items()
                if value is not None
            }
            values.update(os.environ)
        else:
            values = environ
        environment_names = {
            "azure_ai_search_endpoint": "AZURE_AI_SEARCH_ENDPOINT",
            "azure_ai_search_index_name": "AZURE_AI_SEARCH_INDEX_NAME",
            "azure_ai_search_api_key": "AZURE_AI_SEARCH_API_KEY",
            "azure_openai_endpoint": "AZURE_OPENAI_ENDPOINT",
            "azure_openai_api_key": "AZURE_OPENAI_API_KEY",
            "azure_openai_embedding_model": "AZURE_OPENAI_EMBEDDING_MODEL",
            "azure_openai_embedding_deployment": (
                "AZURE_OPENAI_EMBEDDING_DEPLOYMENT"
            ),
            "azure_openai_embedding_dimensions": (
                "AZURE_OPENAI_EMBEDDING_DIMENSIONS"
            ),
            "azure_storage_connection_string": (
                "AZURE_STORAGE_CONNECTION_STRING"
            ),
        }
        settings_values = {
            field: value.strip()
            for field, environment_name in environment_names.items()
            if (value := values.get(environment_name, "").strip())
        }
        return cls.model_validate(settings_values)


class AzureAIFoundrySettings(BaseModel):
    """Optional Azure AI Foundry configuration without client initialization."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
    )

    azure_ai_foundry_endpoint: str | None = Field(default=None, min_length=1)
    azure_ai_foundry_project_name: str | None = Field(default=None, min_length=1)
    azure_ai_foundry_model_deployment: str | None = Field(default=None, min_length=1)
    azure_ai_foundry_api_version: str | None = Field(default=None, min_length=1)
    azure_auth_mode: Literal["managed_identity", "api_key"] = "managed_identity"
    azure_ai_foundry_api_key: SecretStr | None = None

    @field_validator("azure_ai_foundry_endpoint")
    @classmethod
    def require_https_endpoint(cls, value: str | None) -> str | None:
        """Validate endpoint syntax without making a network request."""
        if value is None:
            return None
        parsed = urlsplit(value)
        if (
            parsed.scheme != "https"
            or not parsed.netloc
            or parsed.username is not None
            or parsed.password is not None
        ):
            raise ValueError(
                "must be an HTTPS endpoint URL without embedded credentials"
            )
        return value

    @field_validator("azure_ai_foundry_api_key")
    @classmethod
    def require_nonempty_api_key(
        cls, value: SecretStr | None
    ) -> SecretStr | None:
        if value is not None and not value.get_secret_value().strip():
            raise ValueError("API key must not be empty")
        return value

    @model_validator(mode="after")
    def require_complete_foundry_configuration(self) -> "AzureAIFoundrySettings":
        required_fields = (
            self.azure_ai_foundry_endpoint,
            self.azure_ai_foundry_model_deployment,
        )
        has_foundry_values = any(
            value is not None
            for value in (
                *required_fields,
                self.azure_ai_foundry_project_name,
                self.azure_ai_foundry_api_version,
                self.azure_ai_foundry_api_key,
            )
        )
        if has_foundry_values and not all(
            value is not None for value in required_fields
        ):
            raise ValueError(
                "configure the Foundry endpoint and model deployment together"
            )
        if (
            self.azure_auth_mode == "api_key"
            and self.azure_ai_foundry_api_key is None
        ):
            raise ValueError("API-key authentication requires an API key")
        return self

    @classmethod
    def from_environment(
        cls, environ: Mapping[str, str] | None = None
    ) -> "AzureAIFoundrySettings":
        """Load optional Foundry settings from the project .env and environment."""
        if environ is None:
            from dotenv import dotenv_values

            values = {
                name: value
                for name, value in dotenv_values(_PROJECT_ROOT / ".env").items()
                if value is not None
            }
            values.update(os.environ)
        else:
            values = environ
        environment_names = {
            "azure_ai_foundry_endpoint": "AZURE_AI_FOUNDRY_ENDPOINT",
            "azure_ai_foundry_project_name": "AZURE_AI_FOUNDRY_PROJECT_NAME",
            "azure_ai_foundry_model_deployment": (
                "AZURE_AI_FOUNDRY_MODEL_DEPLOYMENT"
            ),
            "azure_ai_foundry_api_version": "AZURE_AI_FOUNDRY_API_VERSION",
            "azure_auth_mode": "AZURE_AUTH_MODE",
            "azure_ai_foundry_api_key": "AZURE_AI_FOUNDRY_API_KEY",
        }
        settings_values: dict[str, str] = {}
        for field, environment_name in environment_names.items():
            value = values.get(environment_name, "")
            if value.strip():
                settings_values[field] = (
                    value if field == "azure_ai_foundry_api_key" else value.strip()
                )
        return cls.model_validate(settings_values)
