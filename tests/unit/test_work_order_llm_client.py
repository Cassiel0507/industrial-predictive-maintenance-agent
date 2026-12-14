"""Offline tests for the provider-neutral work-order LLM contract."""

import json
import socket
from collections.abc import Mapping

import pytest
from pydantic import ValidationError

from industrial_maintenance.agents.llm_client import (
    InvalidStructuredResponseError,
    MockWorkOrderLLMClient,
    WorkOrderLLMClientError,
    WorkOrderLLMConfigurationError,
    WorkOrderLLMExecutionError,
    WorkOrderLLMRequest,
    validate_work_order_output,
)
from industrial_maintenance.agents.pipeline import (
    DeterministicMockWorkOrderAgent,
    PredictionResult,
    WorkOrderDraft,
)
from industrial_maintenance.knowledge.sop_retrieval import SOPRetrievalResponse


def _request() -> WorkOrderLLMRequest:
    return WorkOrderLLMRequest(
        system_instruction="Return a structured maintenance work-order draft.",
        user_payload={
            "prediction": {
                "target": "Machine failure",
                "label": 1,
                "positive_probability": 0.8,
                "decision_threshold": 0.5,
            },
            "sensor_observations": [],
            "sop_evidence": {"search_query": "Machine failure=1", "chunks": []},
        },
        schema_name="maintenance_work_order",
    )


def _work_order_fixture() -> dict[str, object]:
    prediction = PredictionResult(
        target="Machine failure",
        label=1,
        positive_probability=0.8,
        decision_threshold=0.5,
    )
    draft = DeterministicMockWorkOrderAgent().create_work_order(
        prediction,
        None,
        SOPRetrievalResponse(
            search_query="Machine failure=1",
            chunks=[],
        ),
    )
    return draft.model_dump(mode="json")


def test_schema_is_generated_from_work_order_draft_and_json_serializable() -> None:
    request = _request()
    schema = request.json_schema

    assert schema == WorkOrderDraft.model_json_schema()
    assert json.loads(json.dumps(schema)) == schema
    assert set(WorkOrderDraft.model_fields) <= set(schema["required"])


def test_request_requires_instruction_payload_and_schema_name() -> None:
    with pytest.raises(ValidationError):
        WorkOrderLLMRequest(
            user_payload={"prediction": {}},
            schema_name="maintenance_work_order",
        )
    with pytest.raises(ValidationError):
        WorkOrderLLMRequest(
            system_instruction="Instruction",
            schema_name="maintenance_work_order",
        )
    with pytest.raises(ValidationError):
        WorkOrderLLMRequest(
            system_instruction="Instruction",
            user_payload={"prediction": {}},
        )


@pytest.mark.parametrize(
    "request_values",
    [
        {
            "system_instruction": " ",
            "user_payload": {"prediction": {}},
            "schema_name": "maintenance_work_order",
        },
        {
            "system_instruction": "Instruction",
            "user_payload": {},
            "schema_name": "maintenance_work_order",
        },
        {
            "system_instruction": "Instruction",
            "user_payload": {"invalid": object()},
            "schema_name": "maintenance_work_order",
        },
        {
            "system_instruction": "Instruction",
            "user_payload": {"prediction": {}},
            "schema_name": "maintenance_work_order",
            "json_schema": {"type": "string"},
        },
    ],
)
def test_invalid_request_values_are_rejected(
    request_values: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        WorkOrderLLMRequest(**request_values)


def test_mock_returns_configured_fixture_and_records_exact_request() -> None:
    request = _request()
    fixture = _work_order_fixture()
    client = MockWorkOrderLLMClient(fixture)

    response = client.generate_structured_output(request)

    assert response is fixture
    assert client.received_requests == [request]
    assert client.received_requests[0] is request


def test_mock_accepts_malformed_fixture_for_downstream_validation() -> None:
    request = _request()
    malformed: Mapping[str, object] = {"status": "approved"}
    client = MockWorkOrderLLMClient(malformed)

    response = client.generate_structured_output(request)

    assert response is malformed
    with pytest.raises(InvalidStructuredResponseError):
        validate_work_order_output(response)


def test_valid_output_uses_the_existing_work_order_model() -> None:
    validated = validate_work_order_output(_work_order_fixture())

    assert validated.status == "draft"
    assert validated.human_approval_required is True
    assert validated.recommended_inspection_steps == []
    assert validated.recommended_corrective_actions == []


def test_client_and_validation_errors_are_distinct() -> None:
    configuration_error = WorkOrderLLMConfigurationError("configuration incomplete")
    execution_error = WorkOrderLLMExecutionError("client execution failed")
    response_error = InvalidStructuredResponseError("invalid output")

    assert all(
        isinstance(error, WorkOrderLLMClientError)
        for error in (configuration_error, execution_error, response_error)
    )
    assert type(configuration_error) is not type(execution_error)
    assert type(execution_error) is not type(response_error)


def test_mock_client_does_not_open_network_connections(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def reject_connection(*args: object, **kwargs: object) -> None:
        raise AssertionError("mock client must not use the network")

    monkeypatch.setattr(socket, "create_connection", reject_connection)
    client = MockWorkOrderLLMClient(_work_order_fixture())

    assert client.generate_structured_output(_request())["status"] == "draft"


