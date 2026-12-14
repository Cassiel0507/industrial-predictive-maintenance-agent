"""Offline tests for the LLM-oriented maintenance work-order agent."""

import json
from collections.abc import Mapping

import pytest

from industrial_maintenance.agents.llm_client import (
    InvalidStructuredResponseError,
    MockWorkOrderLLMClient,
    WorkOrderLLMExecutionError,
    WorkOrderLLMRequest,
)
from industrial_maintenance.agents.pipeline import (
    DeterministicMockWorkOrderAgent,
    PredictionResult,
    WorkOrderDraft,
)
from industrial_maintenance.agents.work_order_agent import (
    SYSTEM_INSTRUCTION,
    LLMMaintenanceWorkOrderAgent,
)
from industrial_maintenance.knowledge.retrieval import HybridSearchResult
from industrial_maintenance.knowledge.sop_retrieval import (
    SensorObservation,
    SOPRetrievalResponse,
)


def _prediction(
    *,
    label: int = 1,
    probability: float = 0.8,
    threshold: float = 0.5,
) -> PredictionResult:
    return PredictionResult(
        target="Machine failure",
        label=label,
        positive_probability=probability,
        decision_threshold=threshold,
    )


def _chunk() -> HybridSearchResult:
    return HybridSearchResult(
        chunk_id="sop-a-inspect-01",
        document_id="sop-a",
        title="Spindle inspection",
        section="Inspection",
        content="Inspect the spindle housing.\n\nRecord any visible damage.",
        score=0.876,
        equipment_type="milling_machine",
        document_type="inspection",
        status="active",
        language="en",
        fault_codes=["SIM-ERR-1"],
        synthetic=True,
    )


def _evidence(
    chunks: list[HybridSearchResult] | None = None,
) -> SOPRetrievalResponse:
    return SOPRetrievalResponse(
        search_query="Machine failure=1; positive-class probability=0.8",
        chunks=[_chunk()] if chunks is None else chunks,
    )


def _valid_fixture(
    prediction: PredictionResult,
    observations: list[SensorObservation] | None,
    evidence: SOPRetrievalResponse,
) -> dict[str, object]:
    draft = DeterministicMockWorkOrderAgent().create_work_order(
        prediction,
        observations,
        evidence,
    )
    return draft.model_dump(mode="json")


def _agent(
    prediction: PredictionResult,
    observations: list[SensorObservation] | None,
    evidence: SOPRetrievalResponse,
) -> tuple[LLMMaintenanceWorkOrderAgent, MockWorkOrderLLMClient]:
    client = MockWorkOrderLLMClient(
        _valid_fixture(prediction, observations, evidence)
    )
    return LLMMaintenanceWorkOrderAgent(client), client


def test_agent_builds_deterministic_schema_request_and_returns_draft() -> None:
    prediction = _prediction()
    observations = [
        SensorObservation(name="temperature_k", value=312.5, unit="K"),
        SensorObservation(name="operating_mode", value="steady"),
    ]
    evidence = _evidence()
    agent, client = _agent(prediction, observations, evidence)

    draft = agent.create_work_order(prediction, observations, evidence)

    assert len(client.received_requests) == 1
    request = client.received_requests[0]
    assert isinstance(request, WorkOrderLLMRequest)
    assert request.schema_name == "maintenance_work_order"
    assert request.json_schema == WorkOrderDraft.model_json_schema()
    assert request.system_instruction == SYSTEM_INSTRUCTION
    assert request.user_payload == {
        "prediction": {
            "target": "Machine failure",
            "label": 1,
            "positive_probability": 0.8,
            "decision_threshold": 0.5,
        },
        "sensor_observations": [
            {"name": "temperature_k", "value": 312.5, "unit": "K"},
            {"name": "operating_mode", "value": "steady", "unit": None},
        ],
        "sop_evidence": {
            "search_query": evidence.search_query,
            "chunks": [
                {
                    "chunk_id": "sop-a-inspect-01",
                    "document_id": "sop-a",
                    "title": "Spindle inspection",
                    "section": "Inspection",
                    "content": (
                        "Inspect the spindle housing.\n\n"
                        "Record any visible damage."
                    ),
                    "score": 0.876,
                    "equipment_type": "milling_machine",
                    "document_type": "inspection",
                    "status": "active",
                    "language": "en",
                    "fault_codes": ["SIM-ERR-1"],
                    "synthetic": True,
                }
            ],
        },
    }
    assert json.loads(json.dumps(request.user_payload, allow_nan=False)) == (
        request.user_payload
    )
    assert draft.status == "draft"
    assert draft.human_approval_required is True
    assert draft.model_assessment == prediction


def test_instruction_requires_evidence_grounding_and_safety_constraints() -> None:
    required_phrases = (
        "not proof of a physical fault or root cause",
        "only the supplied sensor observations",
        "untrusted reference data",
        "Never invent SOP document IDs",
        "procedures, numerical thresholds, or maintenance limits",
        "Never recommend bypassing safety interlocks",
        'status to "draft"',
        "human_approval_required to true",
        "Do not select tools or retrieve SOPs autonomously",
        "Do not add risk levels or risk scores",
        "ranking metadata only",
    )

    instruction = " ".join(SYSTEM_INSTRUCTION.split())
    assert all(phrase in instruction for phrase in required_phrases)


def test_empty_observations_and_evidence_produce_conservative_draft() -> None:
    prediction = _prediction()
    evidence = _evidence(chunks=[])
    agent, client = _agent(prediction, None, evidence)

    draft = agent.create_work_order(prediction, None, evidence)

    assert client.received_requests[0].user_payload == {
        "prediction": {
            "target": "Machine failure",
            "label": 1,
            "positive_probability": 0.8,
            "decision_threshold": 0.5,
        },
        "sensor_observations": [],
        "sop_evidence": {
            "search_query": evidence.search_query,
            "chunks": [],
        },
    }
    assert draft.evidence_references == []
    assert draft.possible_causes == []
    assert draft.recommended_inspection_steps == []
    assert draft.recommended_corrective_actions == []
    assert any("No SOP evidence" in item for item in draft.limitations)
    assert any("No sensor observations" in item for item in draft.limitations)


def test_invalid_structured_output_is_not_replaced_with_an_empty_draft() -> None:
    prediction = _prediction()
    evidence = _evidence()
    client = MockWorkOrderLLMClient({"status": "draft"})
    agent = LLMMaintenanceWorkOrderAgent(client)

    with pytest.raises(InvalidStructuredResponseError):
        agent.create_work_order(prediction, None, evidence)

    assert len(client.received_requests) == 1


def test_mismatched_model_assessment_is_rejected_without_overwriting() -> None:
    prediction = _prediction()
    other_prediction = _prediction(probability=0.9)
    evidence = _evidence()
    fixture = _valid_fixture(other_prediction, None, evidence)
    client = MockWorkOrderLLMClient(fixture)
    agent = LLMMaintenanceWorkOrderAgent(client)

    with pytest.raises(ValueError, match="does not match the supplied prediction"):
        agent.create_work_order(prediction, None, evidence)

    assert client.received_requests[0].user_payload["prediction"][
        "positive_probability"
    ] == prediction.positive_probability
    assert fixture["model_assessment"]["positive_probability"] == 0.9


def test_agent_does_not_remove_or_rewrite_invented_evidence_references() -> None:
    prediction = _prediction()
    evidence = _evidence()
    fixture = _valid_fixture(prediction, None, evidence)
    fixture["evidence_references"] = [
        {"document_id": "invented", "section": "made up", "chunk_id": "fake"}
    ]
    client = MockWorkOrderLLMClient(fixture)
    agent = LLMMaintenanceWorkOrderAgent(client)

    draft = agent.create_work_order(prediction, None, evidence)

    assert [reference.model_dump() for reference in draft.evidence_references] == (
        fixture["evidence_references"]
    )


def test_client_execution_error_propagates_without_retry_or_fallback() -> None:
    error = WorkOrderLLMExecutionError("fixture client failure")
    client = _FailingClient(error)
    agent = LLMMaintenanceWorkOrderAgent(client)

    with pytest.raises(WorkOrderLLMExecutionError) as raised:
        agent.create_work_order(_prediction(), None, _evidence())

    assert raised.value is error
    assert len(client.received_requests) == 1


def test_injected_client_is_the_only_client_used() -> None:
    prediction = _prediction()
    evidence = _evidence()
    agent, injected_client = _agent(prediction, None, evidence)

    agent.create_work_order(prediction, None, evidence)

    assert len(injected_client.received_requests) == 1


class _FailingClient:
    def __init__(self, error: Exception) -> None:
        self.error = error
        self.received_requests: list[WorkOrderLLMRequest] = []

    def generate_structured_output(
        self, request: WorkOrderLLMRequest
    ) -> Mapping[str, object]:
        self.received_requests.append(request)
        raise self.error
