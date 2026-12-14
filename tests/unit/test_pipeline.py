"""Offline tests for local maintenance-pipeline orchestration."""

from collections.abc import Mapping, Sequence
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from pydantic import ValidationError

from industrial_maintenance.agents.llm_client import MockWorkOrderLLMClient
from industrial_maintenance.agents.pipeline import (
    DeterministicMockWorkOrderAgent,
    EvidenceReference,
    MaintenancePipeline,
    PredictionResult,
    WorkOrderDraft,
)
from industrial_maintenance.agents.work_order_agent import (
    LLMMaintenanceWorkOrderAgent,
)
from industrial_maintenance.knowledge.retrieval import (
    HybridSearchResult,
    MetadataFilters,
)
from industrial_maintenance.knowledge.sop_retrieval import (
    SensorObservation,
    SOPRetrievalResponse,
    SOPRetrievalService,
)
from industrial_maintenance.ml.dataset import FEATURE_NAMES


def _features(
    *,
    rows: int = 1,
    columns: Sequence[str] = FEATURE_NAMES,
) -> pd.DataFrame:
    values = {
        "product_type": "M",
        "air_temperature_k": 300.0,
        "process_temperature_k": 310.0,
        "rotational_speed_rpm": 1200,
        "torque_nm": 45.0,
        "tool_wear_min": 100,
        "temperature_difference_k": 10.0,
        "estimated_mechanical_power_w": 5654.9,
    }
    return pd.DataFrame(
        [{name: values.get(name, 0) for name in columns} for _ in range(rows)],
        columns=columns,
    )


def _result(
    chunk_id: str = "SOP-001-C0001",
    *,
    document_id: str = "SOP-001",
    section: str = "Inspection",
    content: str = "Original SOP passage.",
    score: float = 0.82,
    fault_codes: list[str] | None = None,
) -> HybridSearchResult:
    return HybridSearchResult(
        chunk_id=chunk_id,
        document_id=document_id,
        title="Spindle overheating",
        section=section,
        content=content,
        score=score,
        equipment_type="milling_machine",
        document_type="troubleshooting",
        status="active",
        language="en",
        fault_codes=fault_codes,
        synthetic=True,
    )


class FakeModelArtifact:
    def __init__(
        self,
        *,
        classes: Sequence[int] = (0, 1),
        probabilities: Sequence[float] = (0.2, 0.8),
        threshold: float = 0.5,
        prediction_error: Exception | None = None,
    ) -> None:
        self.threshold = threshold
        self.classes = np.asarray(classes)
        self.probabilities = np.asarray([probabilities], dtype=float)
        self.prediction_error = prediction_error
        self.probability_calls = 0
        self.label_calls = 0
        self.received_features: list[pd.DataFrame] = []
        self.pipeline = SimpleNamespace(
            named_steps={
                "classifier": SimpleNamespace(classes_=self.classes),
            }
        )

    def predict_proba(self, features: pd.DataFrame) -> np.ndarray:
        self.probability_calls += 1
        self.received_features.append(features)
        if self.prediction_error is not None:
            raise self.prediction_error
        return self.probabilities

    def predict(self, features: pd.DataFrame) -> np.ndarray:
        self.label_calls += 1
        raise AssertionError("Pipeline must not call predict() separately")


class BackendSpy:
    def __init__(
        self,
        results: Sequence[HybridSearchResult] = (),
        *,
        error: Exception | None = None,
    ) -> None:
        self.results = list(results)
        self.error = error
        self.calls: list[tuple[str, int, MetadataFilters | None]] = []

    def hybrid_search(
        self,
        query: str,
        *,
        top_k: int = 5,
        filters: MetadataFilters | None = None,
    ) -> list[HybridSearchResult]:
        self.calls.append((query, top_k, filters))
        if self.error is not None:
            raise self.error
        return self.results[:top_k]


class AgentSpy:
    def __init__(
        self,
        *,
        result: WorkOrderDraft | Mapping[str, object] | None = None,
        error: Exception | None = None,
    ) -> None:
        self.result = result
        self.error = error
        self.calls: list[
            tuple[
                PredictionResult,
                list[SensorObservation] | None,
                SOPRetrievalResponse,
            ]
        ] = []
        self.mock = DeterministicMockWorkOrderAgent()

    def create_work_order(
        self,
        prediction: PredictionResult,
        sensor_observations: list[SensorObservation] | None,
        sop_evidence: SOPRetrievalResponse,
    ) -> WorkOrderDraft | Mapping[str, object]:
        self.calls.append((prediction, sensor_observations, sop_evidence))
        if self.error is not None:
            raise self.error
        if self.result is not None:
            return self.result
        return self.mock.create_work_order(
            prediction,
            sensor_observations,
            sop_evidence,
        )


def _pipeline(
    model: FakeModelArtifact,
    *,
    results: Sequence[HybridSearchResult] = (),
    backend_error: Exception | None = None,
    agent: AgentSpy | None = None,
) -> tuple[MaintenancePipeline, BackendSpy, AgentSpy]:
    backend = BackendSpy(results, error=backend_error)
    agent_spy = agent or AgentSpy()
    pipeline = MaintenancePipeline(
        model=model,
        retrieval_service=SOPRetrievalService(backend),
        work_order_agent=agent_spy,
    )
    return pipeline, backend, agent_spy


@pytest.mark.parametrize(
    ("features", "error_type"),
    [
        (None, TypeError),
        (pd.DataFrame(columns=FEATURE_NAMES), ValueError),
        (_features(rows=2), ValueError),
        (_features(columns=FEATURE_NAMES[:-1]), ValueError),
        (_features(columns=(*FEATURE_NAMES, "unexpected")), ValueError),
        (_features(columns=(*FEATURE_NAMES[1:], FEATURE_NAMES[0])), ValueError),
    ],
)
def test_invalid_feature_inputs_are_rejected(
    features: object,
    error_type: type[Exception],
) -> None:
    pipeline, backend, agent = _pipeline(FakeModelArtifact())

    with pytest.raises(error_type):
        pipeline.run(features)  # type: ignore[arg-type]

    assert backend.calls == []
    assert agent.calls == []


@pytest.mark.parametrize(
    "observations",
    [
        [{"name": "temperature_k", "value": float("nan")}],
        [
            {"name": "torque_nm", "value": 10},
            {"name": "torque_nm", "value": 20},
        ],
    ],
)
def test_invalid_sensor_observations_are_rejected_before_inference(
    observations: list[dict[str, object]],
) -> None:
    model = FakeModelArtifact()
    pipeline, backend, agent = _pipeline(model)

    with pytest.raises((ValidationError, ValueError)):
        pipeline.run(_features(), sensor_observations=observations)

    assert model.probability_calls == 0
    assert backend.calls == []
    assert agent.calls == []


def test_negative_prediction_skips_retrieval_and_agent() -> None:
    model = FakeModelArtifact(
        probabilities=(0.8, 0.2),
        threshold=0.5,
    )
    pipeline, backend, agent = _pipeline(model, results=[_result()])

    response = pipeline.run(_features())

    assert response.prediction.label == 0
    assert response.prediction.positive_probability == 0.2
    assert response.prediction.decision_threshold == 0.5
    assert response.maintenance_analysis_triggered is False
    assert response.retrieval_response is None
    assert response.work_order is None
    assert backend.calls == []
    assert agent.calls == []


def test_saved_threshold_controls_the_prediction_label() -> None:
    model = FakeModelArtifact(
        probabilities=(0.3, 0.7),
        threshold=0.75,
    )
    pipeline, backend, agent = _pipeline(model)

    response = pipeline.run(_features())

    assert response.prediction.label == 0
    assert response.prediction.positive_probability == 0.7
    assert response.prediction.decision_threshold == 0.75
    assert backend.calls == []
    assert agent.calls == []


def test_positive_branch_uses_actual_class_order_and_calls_dependencies_once() -> None:
    model = FakeModelArtifact(
        classes=(1, 0),
        probabilities=(0.85, 0.15),
        threshold=0.75,
    )
    records = [
        _result("chunk-1", content="Original passage one.", fault_codes=["ERR-001"]),
        _result(
            "chunk-2",
            document_id="SOP-002",
            section="Corrective Action",
            content="Original passage two.",
            score=0.71,
        ),
    ]
    agent = AgentSpy()
    pipeline, backend, agent = _pipeline(model, results=records, agent=agent)
    observations = [
        {"name": "torque_nm", "value": 45.0, "unit": "Nm"},
        {"name": "rotational_speed_rpm", "value": 1200, "unit": "rpm"},
    ]
    features = _features()

    response = pipeline.run(
        features,
        sensor_observations=observations,
        fault_codes=["ERR-001"],
    )

    assert response.prediction.label == 1
    assert response.prediction.positive_probability == 0.85
    assert response.prediction.decision_threshold == 0.75
    assert response.maintenance_analysis_triggered is True
    assert len(backend.calls) == 1
    assert backend.calls[0][1] == 5
    assert backend.calls[0][2] == MetadataFilters(fault_codes=["ERR-001"])
    assert len(agent.calls) == 1
    passed_prediction, passed_observations, passed_evidence = agent.calls[0]
    assert passed_prediction == response.prediction
    assert passed_observations == [
        SensorObservation(name="torque_nm", value=45.0, unit="Nm"),
        SensorObservation(
            name="rotational_speed_rpm",
            value=1200,
            unit="rpm",
        ),
    ]
    assert passed_evidence is response.retrieval_response
    assert response.retrieval_response is not None
    assert response.retrieval_response.chunks == records
    assert response.work_order is not None
    assert response.work_order.status == "draft"
    assert response.work_order.human_approval_required is True
    assert response.work_order.recommended_inspection_steps == []
    assert response.work_order.recommended_corrective_actions == []
    assert model.probability_calls == 1
    assert len(model.received_features) == 1
    assert all(received is features for received in model.received_features)
    assert model.label_calls == 0


def test_explicit_top_k_is_forwarded_to_retrieval() -> None:
    model = FakeModelArtifact(threshold=0.5)
    pipeline, backend, _ = _pipeline(model, results=[_result()])

    pipeline.run(_features(), top_k=2)

    assert len(backend.calls) == 1
    assert backend.calls[0][1] == 2


def test_empty_retrieval_results_produce_no_recommendations() -> None:
    model = FakeModelArtifact()
    pipeline, backend, _ = _pipeline(model)

    response = pipeline.run(_features())

    assert len(backend.calls) == 1
    assert response.work_order is not None
    assert response.work_order.evidence_references == []
    assert response.work_order.possible_causes == []
    assert response.work_order.recommended_inspection_steps == []
    assert response.work_order.recommended_corrective_actions == []
    assert any("No SOP evidence" in item for item in response.work_order.limitations)


def test_mock_references_only_supplied_evidence() -> None:
    records = [
        _result("chunk-1", document_id="SOP-001", section="Inspection"),
        _result("chunk-2", document_id="SOP-002", section="Troubleshooting"),
    ]
    pipeline, _, _ = _pipeline(FakeModelArtifact(), results=records)

    response = pipeline.run(_features())

    assert response.work_order is not None
    assert response.work_order.evidence_references == [
        EvidenceReference(
            document_id=chunk.document_id,
            section=chunk.section,
            chunk_id=chunk.chunk_id,
        )
        for chunk in records
    ]
    assert response.work_order.possible_causes == []
    assert response.work_order.recommended_inspection_steps == []
    assert response.work_order.recommended_corrective_actions == []


def test_model_inference_failure_stops_workflow() -> None:
    error = RuntimeError("model inference failed")
    model = FakeModelArtifact(prediction_error=error)
    pipeline, backend, agent = _pipeline(model)

    with pytest.raises(RuntimeError, match="model inference failed") as raised:
        pipeline.run(_features())

    assert raised.value is error
    assert backend.calls == []
    assert agent.calls == []


def test_inconsistent_prediction_result_is_rejected() -> None:
    with pytest.raises(ValidationError, match="must match"):
        PredictionResult(
            target="Machine failure",
            label=0,
            positive_probability=0.8,
            decision_threshold=0.5,
        )


def test_invalid_model_class_order_is_rejected() -> None:
    model = FakeModelArtifact(classes=(0, 2), probabilities=(0.5, 0.5))
    pipeline, backend, agent = _pipeline(model)

    with pytest.raises(ValueError, match="classes must be exactly 0 and 1"):
        pipeline.run(_features())

    assert backend.calls == []
    assert agent.calls == []


def test_retrieval_failure_stops_before_agent() -> None:
    error = RuntimeError("retrieval unavailable")
    pipeline, backend, agent = _pipeline(
        FakeModelArtifact(),
        backend_error=error,
    )

    with pytest.raises(RuntimeError, match="retrieval unavailable") as raised:
        pipeline.run(_features())

    assert raised.value is error
    assert len(backend.calls) == 1
    assert agent.calls == []


def test_agent_failure_is_propagated() -> None:
    error = RuntimeError("agent failed")
    agent = AgentSpy(error=error)
    pipeline, backend, _ = _pipeline(FakeModelArtifact(), agent=agent)

    with pytest.raises(RuntimeError, match="agent failed") as raised:
        pipeline.run(_features())

    assert raised.value is error
    assert len(backend.calls) == 1
    assert len(agent.calls) == 1


def test_invalid_agent_output_is_rejected() -> None:
    agent = AgentSpy(result={"status": "approved"})
    pipeline, _, _ = _pipeline(FakeModelArtifact(), agent=agent)

    with pytest.raises(ValidationError):
        pipeline.run(_features())


def test_agent_model_assessment_must_match_pipeline_prediction() -> None:
    agent = AgentSpy(
        result={
            "status": "draft",
            "fault_summary": "Draft summary.",
            "model_assessment": {
                "target": "Machine failure",
                "label": 0,
                "positive_probability": 0.2,
                "decision_threshold": 0.5,
            },
            "observed_facts": [],
            "possible_causes": [],
            "recommended_inspection_steps": [],
            "recommended_corrective_actions": [],
            "evidence_references": [],
            "human_approval_required": True,
            "limitations": [],
        }
    )
    pipeline, _, _ = _pipeline(FakeModelArtifact(), agent=agent)

    with pytest.raises(ValueError, match="must match the pipeline prediction"):
        pipeline.run(_features())


def test_agent_cannot_reference_unsupplied_evidence() -> None:
    agent = AgentSpy(
        result={
            "status": "draft",
            "fault_summary": "Draft summary.",
            "model_assessment": {
                "target": "Machine failure",
                "label": 1,
                "positive_probability": 0.8,
                "decision_threshold": 0.5,
            },
            "observed_facts": [],
            "possible_causes": [],
            "recommended_inspection_steps": [],
            "recommended_corrective_actions": [],
            "evidence_references": [
                {
                    "document_id": "invented",
                    "section": "invented",
                    "chunk_id": "invented",
                }
            ],
            "human_approval_required": True,
            "limitations": [],
        }
    )
    pipeline, _, _ = _pipeline(FakeModelArtifact(), agent=agent)

    with pytest.raises(ValueError, match="evidence not supplied"):
        pipeline.run(_features())


def test_top_k_must_be_positive_integer() -> None:
    pipeline, backend, agent = _pipeline(FakeModelArtifact())

    with pytest.raises(ValueError, match="top_k"):
        pipeline.run(_features(), top_k=True)

    assert backend.calls == []
    assert agent.calls == []


def test_pipeline_injects_mock_llm_work_order_agent_for_positive_prediction() -> None:
    model = FakeModelArtifact()
    records = [
        _result(
            "retrieved-chunk",
            content="Original SOP text with exact provenance.",
            fault_codes=["SIM-ERR-1"],
        )
    ]
    backend = BackendSpy(records)
    prediction = PredictionResult(
        target="Machine failure",
        label=1,
        positive_probability=0.8,
        decision_threshold=0.5,
    )
    sensor_observations = [
        SensorObservation(name="torque_nm", value=45.0, unit="Nm")
    ]
    seed_work_order = DeterministicMockWorkOrderAgent().create_work_order(
        prediction,
        sensor_observations,
        SOPRetrievalResponse(search_query="fixture", chunks=records),
    )
    llm_client = MockWorkOrderLLMClient(seed_work_order.model_dump(mode="json"))
    work_order_agent = LLMMaintenanceWorkOrderAgent(llm_client)
    pipeline = MaintenancePipeline(
        model=model,
        retrieval_service=SOPRetrievalService(backend),
        work_order_agent=work_order_agent,
    )
    features = _features()

    response = pipeline.run(
        features,
        sensor_observations=[
            {"name": "torque_nm", "value": 45.0, "unit": "Nm"}
        ],
    )

    assert len(backend.calls) == 1
    assert len(llm_client.received_requests) == 1
    request_payload = llm_client.received_requests[0].user_payload
    assert request_payload["prediction"] == response.prediction.model_dump(
        mode="json"
    )
    assert request_payload["sensor_observations"] == [
        {"name": "torque_nm", "value": 45.0, "unit": "Nm"}
    ]
    assert response.retrieval_response is not None
    assert request_payload["sop_evidence"] == {
        "search_query": response.retrieval_response.search_query,
        "chunks": [
            record.model_dump(mode="json", exclude_none=True) for record in records
        ],
    }
    assert response.work_order == seed_work_order
    assert response.work_order is not None
    assert response.work_order.status == "draft"
    assert response.work_order.human_approval_required is True


def test_negative_prediction_skips_injected_llm_client_and_retrieval() -> None:
    model = FakeModelArtifact(probabilities=(0.8, 0.2))
    backend = BackendSpy([_result()])
    seed_work_order = DeterministicMockWorkOrderAgent().create_work_order(
        PredictionResult(
            target="Machine failure",
            label=1,
            positive_probability=0.8,
            decision_threshold=0.5,
        ),
        None,
        SOPRetrievalResponse(search_query="fixture", chunks=[]),
    )
    client = MockWorkOrderLLMClient(seed_work_order.model_dump(mode="json"))
    pipeline = MaintenancePipeline(
        model=model,
        retrieval_service=SOPRetrievalService(backend),
        work_order_agent=LLMMaintenanceWorkOrderAgent(client),
    )

    response = pipeline.run(_features())

    assert response.prediction.label == 0
    assert response.work_order is None
    assert backend.calls == []
    assert client.received_requests == []


def test_pipeline_rejects_invented_references_from_llm_agent() -> None:
    model = FakeModelArtifact()
    records = [_result("actual-chunk")]
    backend = BackendSpy(records)
    prediction = PredictionResult(
        target="Machine failure",
        label=1,
        positive_probability=0.8,
        decision_threshold=0.5,
    )
    seed_work_order = DeterministicMockWorkOrderAgent().create_work_order(
        prediction,
        None,
        SOPRetrievalResponse(search_query="fixture", chunks=records),
    )
    fixture = seed_work_order.model_dump(mode="json")
    fixture["evidence_references"] = [
        {"document_id": "invented", "section": "invented", "chunk_id": "invented"}
    ]
    client = MockWorkOrderLLMClient(fixture)
    pipeline = MaintenancePipeline(
        model=model,
        retrieval_service=SOPRetrievalService(backend),
        work_order_agent=LLMMaintenanceWorkOrderAgent(client),
    )

    with pytest.raises(ValueError, match="evidence not supplied"):
        pipeline.run(_features())

    assert len(backend.calls) == 1
    assert len(client.received_requests) == 1
