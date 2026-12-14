"""Offline tests for optional Azure AI Foundry settings."""

import socket
from pathlib import Path

import pytest
from pydantic import ValidationError

from industrial_maintenance import config
from industrial_maintenance.config import AzureAIFoundrySettings

_ENDPOINT = "https://example.services.ai.azure.com"
_PROJECT = "maintenance-project"
_DEPLOYMENT = "work-order-chat"


def _managed_identity_environment() -> dict[str, str]:
    return {
        "AZURE_AI_FOUNDRY_ENDPOINT": _ENDPOINT,
        "AZURE_AI_FOUNDRY_PROJECT_NAME": _PROJECT,
        "AZURE_AI_FOUNDRY_MODEL_DEPLOYMENT": _DEPLOYMENT,
        "AZURE_AUTH_MODE": "managed_identity",
    }


def test_empty_foundry_configuration_is_valid_for_local_development() -> None:
    settings = AzureAIFoundrySettings.from_environment({})

    assert settings.azure_ai_foundry_endpoint is None
    assert settings.azure_ai_foundry_project_name is None
    assert settings.azure_ai_foundry_model_deployment is None
    assert settings.azure_ai_foundry_api_version is None
    assert settings.azure_ai_foundry_api_key is None
    assert settings.azure_auth_mode == "managed_identity"


def test_complete_managed_identity_configuration_is_valid() -> None:
    settings = AzureAIFoundrySettings.from_environment(_managed_identity_environment())

    assert settings.azure_ai_foundry_endpoint == _ENDPOINT
    assert settings.azure_ai_foundry_project_name == _PROJECT
    assert settings.azure_ai_foundry_model_deployment == _DEPLOYMENT
    assert settings.azure_auth_mode == "managed_identity"


def test_complete_api_key_configuration_is_valid_and_secret_is_masked() -> None:
    secret = "local-test-key-value"
    environment = _managed_identity_environment()
    environment["AZURE_AUTH_MODE"] = "api_key"
    environment["AZURE_AI_FOUNDRY_API_KEY"] = secret

    settings = AzureAIFoundrySettings.from_environment(environment)

    assert settings.azure_ai_foundry_api_key is not None
    assert settings.azure_ai_foundry_api_key.get_secret_value() == secret
    assert secret not in repr(settings)
    assert secret not in str(settings)


def test_api_key_mode_requires_a_key() -> None:
    environment = _managed_identity_environment()
    environment["AZURE_AUTH_MODE"] = "api_key"

    with pytest.raises(ValidationError, match="requires an API key"):
        AzureAIFoundrySettings.from_environment(environment)


@pytest.mark.parametrize(
    "partial_environment",
    [
        {"AZURE_AI_FOUNDRY_ENDPOINT": _ENDPOINT},
        {"AZURE_AI_FOUNDRY_PROJECT_NAME": _PROJECT},
        {"AZURE_AI_FOUNDRY_MODEL_DEPLOYMENT": _DEPLOYMENT},
        {"AZURE_AI_FOUNDRY_API_VERSION": "preview-version"},
    ],
)
def test_partial_foundry_configuration_is_rejected(
    partial_environment: dict[str, str],
) -> None:
    with pytest.raises(ValidationError, match="configure the Foundry endpoint"):
        AzureAIFoundrySettings.from_environment(partial_environment)


def test_invalid_authentication_mode_is_rejected() -> None:
    with pytest.raises(ValidationError):
        AzureAIFoundrySettings.from_environment({"AZURE_AUTH_MODE": "client_secret"})


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://example.services.ai.azure.com",
        "https://user:password@example.services.ai.azure.com",
    ],
)
def test_insecure_or_credential_endpoint_is_rejected(endpoint: str) -> None:
    environment = _managed_identity_environment()
    environment["AZURE_AI_FOUNDRY_ENDPOINT"] = endpoint

    with pytest.raises(ValidationError):
        AzureAIFoundrySettings.from_environment(environment)


def test_secret_is_not_exposed_in_configuration_validation_error() -> None:
    secret = "do-not-show-this-foundry-key"
    with pytest.raises(ValidationError) as raised:
        AzureAIFoundrySettings.from_environment(
            {
                "AZURE_AI_FOUNDRY_ENDPOINT": _ENDPOINT,
                "AZURE_AI_FOUNDRY_API_KEY": secret,
            }
        )

    assert secret not in str(raised.value)


def test_settings_loading_does_not_open_network_connections(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def reject_connection(*args: object, **kwargs: object) -> None:
        raise AssertionError("settings validation must not use the network")

    monkeypatch.setattr(socket, "create_connection", reject_connection)

    settings = AzureAIFoundrySettings.from_environment(_managed_identity_environment())

    assert settings.azure_ai_foundry_project_name == _PROJECT


def test_resource_endpoint_does_not_require_a_project_name() -> None:
    environment = _managed_identity_environment()
    del environment["AZURE_AI_FOUNDRY_PROJECT_NAME"]

    settings = AzureAIFoundrySettings.from_environment(environment)

    assert settings.azure_ai_foundry_project_name is None
    assert settings.azure_ai_foundry_model_deployment == _DEPLOYMENT


def test_foundry_loads_project_dotenv_and_process_environment_takes_priority(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / ".env").write_text(
        "AZURE_AI_FOUNDRY_ENDPOINT=https://example.services.ai.azure.com\n"
        "AZURE_AI_FOUNDRY_MODEL_DEPLOYMENT=dotenv-deployment\n"
        "AZURE_AUTH_MODE=api_key\n"
        "AZURE_AI_FOUNDRY_API_KEY=dotenv-test-key\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(config, "_PROJECT_ROOT", tmp_path)
    for name in (
        "AZURE_AI_FOUNDRY_ENDPOINT",
        "AZURE_AI_FOUNDRY_PROJECT_NAME",
        "AZURE_AI_FOUNDRY_MODEL_DEPLOYMENT",
        "AZURE_AI_FOUNDRY_API_VERSION",
        "AZURE_AUTH_MODE",
        "AZURE_AI_FOUNDRY_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)

    settings = AzureAIFoundrySettings.from_environment()
    assert settings.azure_ai_foundry_model_deployment == "dotenv-deployment"
    assert settings.azure_ai_foundry_api_key.get_secret_value() == "dotenv-test-key"

    monkeypatch.setenv("AZURE_AI_FOUNDRY_MODEL_DEPLOYMENT", "environment-deployment")
    monkeypatch.setenv("AZURE_AI_FOUNDRY_API_KEY", "environment-test-key")
    settings = AzureAIFoundrySettings.from_environment()
    assert settings.azure_ai_foundry_model_deployment == "environment-deployment"
    assert (
        settings.azure_ai_foundry_api_key.get_secret_value() == "environment-test-key"
    )
