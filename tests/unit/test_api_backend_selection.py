"""Offline tests for selecting the API's SOP retrieval backend."""

import importlib
import sys
import types
from pathlib import Path
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from industrial_maintenance import config
from industrial_maintenance.agents.llm_client import WorkOrderLLMConfigurationError
from industrial_maintenance.agents.pipeline import DeterministicMockWorkOrderAgent
from industrial_maintenance.agents.work_order_agent import LLMMaintenanceWorkOrderAgent
from industrial_maintenance.config import AzureSearchSettings

app_module = importlib.import_module("industrial_maintenance.api.app")


def _prepare_app(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> tuple[Path, Mock, Mock, Mock]:
    project_root = tmp_path / "project"
    project_root.mkdir()
    monkeypatch.setattr(config, "_PROJECT_ROOT", project_root)
    monkeypatch.delenv("SOP_RETRIEVAL_BACKEND", raising=False)
    monkeypatch.delenv("WORK_ORDER_LLM_BACKEND", raising=False)
    monkeypatch.delenv("INDUSTRIAL_MAINTENANCE_MODEL_ARTIFACT", raising=False)

    artifact_path = tmp_path / "model.joblib"
    artifact_path.touch()
    monkeypatch.setattr(app_module, "load_model_artifact", lambda _: object())

    service = object()
    service_factory = Mock(return_value=service)
    pipeline_factory = Mock(return_value=object())
    mock_backend_factory = Mock(return_value=object())
    monkeypatch.setattr(app_module, "SOPRetrievalService", service_factory)
    monkeypatch.setattr(app_module, "MaintenancePipeline", pipeline_factory)
    monkeypatch.setattr(app_module, "MockHybridSearchBackend", mock_backend_factory)
    return artifact_path, service_factory, pipeline_factory, mock_backend_factory


@pytest.mark.parametrize("configured_mode", [None, "mock"])
def test_mock_backend_is_default_and_explicit_mode_never_creates_azure_client(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    configured_mode: str | None,
) -> None:
    (
        artifact_path,
        service_factory,
        pipeline_factory,
        mock_backend_factory,
    ) = _prepare_app(monkeypatch, tmp_path)
    if configured_mode is not None:
        monkeypatch.setenv("SOP_RETRIEVAL_BACKEND", configured_mode)

    azure_backend_factory = Mock(side_effect=AssertionError("Azure backend created"))
    search_client_factory = Mock(side_effect=AssertionError("Search client created"))
    azure_module = types.ModuleType(
        "industrial_maintenance.knowledge.azure_search_backend"
    )
    azure_module.AzureSearchBackend = azure_backend_factory
    monkeypatch.setitem(
        sys.modules,
        "industrial_maintenance.knowledge.azure_search_backend",
        azure_module,
    )

    app_module.create_app(model_artifact_path=artifact_path)

    mock_backend_factory.assert_called_once_with([])
    azure_backend_factory.assert_not_called()
    search_client_factory.assert_not_called()
    service_factory.assert_called_once_with(mock_backend_factory.return_value)
    assert (
        pipeline_factory.call_args.kwargs["retrieval_service"]
        is service_factory.return_value
    )


@pytest.mark.parametrize("configured_mode", [None, "mock"])
def test_work_order_mock_is_default_and_does_not_create_foundry_client(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    configured_mode: str | None,
) -> None:
    artifact_path, _, pipeline_factory, _ = _prepare_app(monkeypatch, tmp_path)
    if configured_mode is not None:
        monkeypatch.setenv("WORK_ORDER_LLM_BACKEND", configured_mode)
    from industrial_maintenance.agents import azure_foundry_client

    client_factory = Mock(side_effect=AssertionError("Foundry client created"))
    monkeypatch.setattr(azure_foundry_client, "OpenAI", client_factory)

    app_module.create_app(model_artifact_path=artifact_path)

    assert isinstance(
        pipeline_factory.call_args.kwargs["work_order_agent"],
        DeterministicMockWorkOrderAgent,
    )
    client_factory.assert_not_called()


def test_azure_foundry_agent_is_injected_into_pipeline(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    artifact_path, _, pipeline_factory, _ = _prepare_app(monkeypatch, tmp_path)
    monkeypatch.setenv("WORK_ORDER_LLM_BACKEND", "azure_foundry")
    monkeypatch.setenv(
        "AZURE_AI_FOUNDRY_ENDPOINT", "https://example.services.ai.azure.com"
    )
    monkeypatch.setenv("AZURE_AI_FOUNDRY_MODEL_DEPLOYMENT", "test-deployment")
    monkeypatch.setenv("AZURE_AUTH_MODE", "api_key")
    monkeypatch.setenv("AZURE_AI_FOUNDRY_API_KEY", "test-key")
    from industrial_maintenance.agents import azure_foundry_client

    sdk = Mock()
    factory = Mock(return_value=sdk)
    monkeypatch.setattr(azure_foundry_client, "OpenAI", factory)

    app_module.create_app(model_artifact_path=artifact_path)

    agent = pipeline_factory.call_args.kwargs["work_order_agent"]
    assert isinstance(agent, LLMMaintenanceWorkOrderAgent)
    assert isinstance(
        agent._client, azure_foundry_client.AzureFoundryWorkOrderLLMClient
    )
    factory.assert_called_once_with(
        base_url="https://example.services.ai.azure.com/openai/v1/",
        api_key="test-key",
    )
    sdk.responses.create.assert_not_called()


def test_azure_foundry_missing_configuration_does_not_fall_back(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    artifact_path, _, pipeline_factory, _ = _prepare_app(monkeypatch, tmp_path)
    monkeypatch.setenv("WORK_ORDER_LLM_BACKEND", "azure_foundry")
    for name in (
        "AZURE_AI_FOUNDRY_ENDPOINT",
        "AZURE_AI_FOUNDRY_PROJECT_NAME",
        "AZURE_AI_FOUNDRY_MODEL_DEPLOYMENT",
        "AZURE_AI_FOUNDRY_API_VERSION",
        "AZURE_AUTH_MODE",
        "AZURE_AI_FOUNDRY_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    mock_factory = Mock(side_effect=AssertionError("mock agent created"))
    monkeypatch.setattr(app_module, "DeterministicMockWorkOrderAgent", mock_factory)

    with pytest.raises(
        WorkOrderLLMConfigurationError,
        match="requires AZURE_AUTH_MODE=api_key",
    ):
        app_module.create_app(model_artifact_path=artifact_path)
    mock_factory.assert_not_called()
    pipeline_factory.assert_not_called()


def test_azure_backend_is_created_and_injected_only_when_selected(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    artifact_path, service_factory, pipeline_factory, mock_backend_factory = (
        _prepare_app(monkeypatch, tmp_path)
    )
    monkeypatch.setenv("SOP_RETRIEVAL_BACKEND", "azure")
    settings = object()
    settings_loader = Mock(return_value=settings)
    monkeypatch.setattr(AzureSearchSettings, "from_environment", settings_loader)

    backend = object()
    azure_backend_factory = Mock(return_value=backend)
    azure_module = types.ModuleType(
        "industrial_maintenance.knowledge.azure_search_backend"
    )
    azure_module.AzureSearchBackend = azure_backend_factory
    monkeypatch.setitem(
        sys.modules,
        "industrial_maintenance.knowledge.azure_search_backend",
        azure_module,
    )

    app_module.create_app(model_artifact_path=artifact_path)

    settings_loader.assert_called_once_with()
    azure_backend_factory.assert_called_once_with(settings)
    mock_backend_factory.assert_not_called()
    service_factory.assert_called_once_with(backend)
    assert (
        pipeline_factory.call_args.kwargs["retrieval_service"]
        is service_factory.return_value
    )


def test_azure_mode_with_missing_settings_fails_without_fallback(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    artifact_path, _, _, mock_backend_factory = _prepare_app(monkeypatch, tmp_path)
    monkeypatch.setenv("SOP_RETRIEVAL_BACKEND", "azure")
    for variable in (
        "AZURE_AI_SEARCH_ENDPOINT",
        "AZURE_AI_SEARCH_INDEX_NAME",
        "AZURE_AI_SEARCH_API_KEY",
    ):
        monkeypatch.delenv(variable, raising=False)

    azure_backend_module = importlib.import_module(
        "industrial_maintenance.knowledge.azure_search_backend"
    )
    search_client_factory = Mock(side_effect=AssertionError("Search client created"))
    monkeypatch.setattr(azure_backend_module, "SearchClient", search_client_factory)

    with pytest.raises(ValueError, match="Configure the following Azure AI Search"):
        app_module.create_app(model_artifact_path=artifact_path)

    mock_backend_factory.assert_not_called()
    search_client_factory.assert_not_called()


def test_unknown_backend_fails_validation_without_creating_a_backend(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    artifact_path, _, _, mock_backend_factory = _prepare_app(monkeypatch, tmp_path)
    monkeypatch.setenv("SOP_RETRIEVAL_BACKEND", "unsupported")
    azure_backend_factory = Mock()
    azure_module = types.ModuleType(
        "industrial_maintenance.knowledge.azure_search_backend"
    )
    azure_module.AzureSearchBackend = azure_backend_factory
    monkeypatch.setitem(
        sys.modules,
        "industrial_maintenance.knowledge.azure_search_backend",
        azure_module,
    )

    with pytest.raises(ValidationError):
        app_module.create_app(model_artifact_path=artifact_path)

    mock_backend_factory.assert_not_called()
    azure_backend_factory.assert_not_called()
