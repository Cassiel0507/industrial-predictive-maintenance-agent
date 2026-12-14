"""Tests for provider-neutral application configuration."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from industrial_maintenance import config
from industrial_maintenance.config import ApplicationSettings


def test_settings_default_to_local_environment() -> None:
    settings = ApplicationSettings()

    assert settings.environment == "local"
    assert settings.sop_retrieval_backend == "mock"
    assert settings.work_order_llm_backend == "mock"


def test_application_settings_load_retrieval_backend_from_environment() -> None:
    settings = ApplicationSettings.from_environment(
        {
            "APP_ENV": "test",
            "SOP_RETRIEVAL_BACKEND": "azure",
        }
    )

    assert settings.environment == "test"
    assert settings.sop_retrieval_backend == "azure"


def test_application_settings_reject_unknown_retrieval_backend() -> None:
    with pytest.raises(ValidationError):
        ApplicationSettings.from_environment(
            {"SOP_RETRIEVAL_BACKEND": "unsupported"}
        )


def test_application_settings_validate_work_order_llm_backend() -> None:
    assert (
        ApplicationSettings.from_environment(
            {"WORK_ORDER_LLM_BACKEND": "azure_foundry"}
        ).work_order_llm_backend
        == "azure_foundry"
    )
    with pytest.raises(ValidationError):
        ApplicationSettings.from_environment({"WORK_ORDER_LLM_BACKEND": "unknown"})


def test_application_settings_load_dotenv_with_process_environment_precedence(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / ".env").write_text(
        "APP_ENV=test\nSOP_RETRIEVAL_BACKEND=azure\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(config, "_PROJECT_ROOT", tmp_path)
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("SOP_RETRIEVAL_BACKEND", raising=False)

    dotenv_settings = ApplicationSettings.from_environment()
    monkeypatch.setenv("SOP_RETRIEVAL_BACKEND", "mock")
    environment_settings = ApplicationSettings.from_environment()

    assert dotenv_settings.environment == "test"
    assert dotenv_settings.sop_retrieval_backend == "azure"
    assert environment_settings.sop_retrieval_backend == "mock"


def test_settings_accept_production_environment() -> None:
    settings = ApplicationSettings(environment="production")

    assert settings.environment == "production"


def test_settings_reject_unknown_environment() -> None:
    with pytest.raises(ValidationError):
        ApplicationSettings(environment="unsupported")
