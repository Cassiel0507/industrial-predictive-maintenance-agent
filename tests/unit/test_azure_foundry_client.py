"""Offline tests for the Azure Foundry Responses API adapter."""

import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from openai import APIConnectionError, AuthenticationError, RateLimitError
from pydantic import SecretStr

from industrial_maintenance.agents import azure_foundry_client
from industrial_maintenance.agents.azure_foundry_client import (
    AzureFoundryWorkOrderLLMClient,
)
from industrial_maintenance.agents.llm_client import (
    InvalidStructuredResponseError,
    WorkOrderLLMConfigurationError,
    WorkOrderLLMExecutionError,
    WorkOrderLLMRequest,
    validate_work_order_output,
)
from industrial_maintenance.agents.pipeline import (
    DeterministicMockWorkOrderAgent,
    PredictionResult,
)
from industrial_maintenance.config import AzureAIFoundrySettings
from industrial_maintenance.knowledge.sop_retrieval import SOPRetrievalResponse

_ENDPOINT = "https://example.services.ai.azure.com"


def _settings(endpoint: str = _ENDPOINT) -> AzureAIFoundrySettings:
    return AzureAIFoundrySettings(
        azure_ai_foundry_endpoint=endpoint,
        azure_ai_foundry_model_deployment="test-deployment",
        azure_auth_mode="api_key",
        azure_ai_foundry_api_key=SecretStr("test-key"),
    )


def _request() -> WorkOrderLLMRequest:
    return WorkOrderLLMRequest(
        system_instruction="Create a draft.",
        user_payload={"prediction": "fixture"},
        schema_name="maintenance_work_order",
    )


def _response(
    content: list[SimpleNamespace], *, status: str = "completed"
) -> SimpleNamespace:
    message = SimpleNamespace(type="message", status="completed", content=content)
    return SimpleNamespace(status=status, output=[message])


def _text(value: str) -> SimpleNamespace:
    return SimpleNamespace(type="output_text", text=value)


@pytest.mark.parametrize(
    "endpoint",
    [
        _ENDPOINT,
        _ENDPOINT + "/",
        _ENDPOINT + "/openai/v1",
        _ENDPOINT + "/openai/v1/",
        _ENDPOINT + "/openai/v1/responses",
        _ENDPOINT + "/openai/v1/responses/",
    ],
)
def test_client_normalizes_endpoint_and_uses_configured_api_key(
    monkeypatch: pytest.MonkeyPatch, endpoint: str
) -> None:
    factory = Mock()
    monkeypatch.setattr(azure_foundry_client, "OpenAI", factory)

    AzureFoundryWorkOrderLLMClient(_settings(endpoint))

    factory.assert_called_once_with(
        base_url=_ENDPOINT + "/openai/v1/", api_key="test-key"
    )


@pytest.mark.parametrize(
    "endpoint",
    [
        _ENDPOINT + "/other",
        _ENDPOINT + "/openai/v1/responses?api-version=old",
        _ENDPOINT + "/#fragment",
    ],
)
def test_client_rejects_ambiguous_endpoint(
    monkeypatch: pytest.MonkeyPatch, endpoint: str
) -> None:
    factory = Mock()
    monkeypatch.setattr(azure_foundry_client, "OpenAI", factory)
    with pytest.raises(WorkOrderLLMConfigurationError):
        AzureFoundryWorkOrderLLMClient(_settings(endpoint))
    factory.assert_not_called()


def test_response_request_and_work_order_validation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sdk = Mock()
    monkeypatch.setattr(azure_foundry_client, "OpenAI", Mock(return_value=sdk))
    prediction = PredictionResult(
        target="Machine failure",
        label=1,
        positive_probability=0.8,
        decision_threshold=0.5,
    )
    expected = DeterministicMockWorkOrderAgent().create_work_order(
        prediction,
        None,
        SOPRetrievalResponse(search_query="fixture", chunks=[]),
    )
    sdk.responses.create.return_value = _response([_text(expected.model_dump_json())])
    request = _request()
    original_schema = json.loads(json.dumps(request.json_schema))

    result = AzureFoundryWorkOrderLLMClient(_settings()).generate_structured_output(
        request
    )

    assert validate_work_order_output(result) == expected
    kwargs = sdk.responses.create.call_args.kwargs
    assert kwargs["model"] == "test-deployment"
    assert kwargs["instructions"] == request.system_instruction
    assert json.loads(kwargs["input"]) == request.user_payload
    assert set(kwargs) == {"model", "instructions", "input", "text"}
    schema_format = kwargs["text"]["format"]
    assert schema_format["type"] == "json_schema"
    assert schema_format["name"] == request.schema_name
    assert schema_format["strict"] is True
    schema = schema_format["schema"]
    assert schema["required"] == original_schema["required"]
    assert (
        schema["$defs"]["EvidenceReference"]["required"]
        == (original_schema["$defs"]["EvidenceReference"]["required"])
    )
    assert schema["properties"]["status"]["enum"] == ["draft"]
    assert schema["properties"]["human_approval_required"]["enum"] == [True]
    assert "minLength" not in json.dumps(schema)
    assert "minItems" not in json.dumps(schema)
    assert "minimum" not in json.dumps(schema)
    assert "maximum" not in json.dumps(schema)
    assert request.json_schema == original_schema


@pytest.mark.parametrize(
    ("response", "error", "match"),
    [
        (
            _response([SimpleNamespace(type="refusal", refusal="no")]),
            WorkOrderLLMExecutionError,
            "refused",
        ),
        (
            _response([_text("{}")], status="incomplete"),
            WorkOrderLLMExecutionError,
            "did not complete",
        ),
        (
            _response([], status="failed"),
            WorkOrderLLMExecutionError,
            "did not complete",
        ),
        (_response([]), InvalidStructuredResponseError, "structured output"),
        (
            _response([_text("not json")]),
            InvalidStructuredResponseError,
            "invalid JSON",
        ),
        (_response([_text("[]")]), InvalidStructuredResponseError, "JSON object"),
        (
            _response([_text("{}"), _text("{}")]),
            InvalidStructuredResponseError,
            "structured output",
        ),
    ],
)
def test_invalid_responses_raise_explicit_errors(
    monkeypatch: pytest.MonkeyPatch,
    response: SimpleNamespace,
    error: type[Exception],
    match: str,
) -> None:
    sdk = Mock()
    sdk.responses.create.return_value = response
    monkeypatch.setattr(azure_foundry_client, "OpenAI", Mock(return_value=sdk))
    with pytest.raises(error, match=match):
        AzureFoundryWorkOrderLLMClient(_settings()).generate_structured_output(
            _request()
        )


@pytest.mark.parametrize(
    "error_type", [APIConnectionError, AuthenticationError, RateLimitError]
)
def test_sdk_errors_propagate_without_fallback(
    monkeypatch: pytest.MonkeyPatch, error_type: type[Exception]
) -> None:
    sdk = Mock()
    error = error_type.__new__(error_type)
    Exception.__init__(error, "SDK failure")
    sdk.responses.create.side_effect = error
    monkeypatch.setattr(azure_foundry_client, "OpenAI", Mock(return_value=sdk))

    with pytest.raises(error_type) as raised:
        AzureFoundryWorkOrderLLMClient(_settings()).generate_structured_output(
            _request()
        )
    assert raised.value is error


def test_incomplete_or_wrong_auth_configuration_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    factory = Mock()
    monkeypatch.setattr(azure_foundry_client, "OpenAI", factory)
    with pytest.raises(WorkOrderLLMConfigurationError, match="api_key"):
        AzureFoundryWorkOrderLLMClient(AzureAIFoundrySettings())
    incomplete = AzureAIFoundrySettings.model_construct(
        azure_auth_mode="api_key",
        azure_ai_foundry_endpoint=None,
        azure_ai_foundry_model_deployment=None,
        azure_ai_foundry_api_key=SecretStr("test-key"),
    )
    with pytest.raises(WorkOrderLLMConfigurationError, match="endpoint"):
        AzureFoundryWorkOrderLLMClient(incomplete)
    factory.assert_not_called()


def test_old_sdk_without_responses_api_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(azure_foundry_client, "OpenAI", Mock(return_value=object()))
    with pytest.raises(WorkOrderLLMConfigurationError, match="Responses API"):
        AzureFoundryWorkOrderLLMClient(_settings())
