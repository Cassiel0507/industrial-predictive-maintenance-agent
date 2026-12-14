"""Local FastAPI tests with injected deterministic pipeline dependencies."""

from collections.abc import Mapping, Sequence
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sklearn.dummy import DummyClassifier
from sklearn.pipeline import Pipeline

from industrial_maintenance.agents.llm_client import (
    MockWorkOrderLLMClient,
    WorkOrderLLMExecutionError,
    WorkOrderLLMRequest,
)
from industrial_maintenance.agents.pipeline import (
    DeterministicMockWorkOrderAgent,
    MaintenancePipeline,
    PredictionResult,
    WorkOrderDraft,
)
from industrial_maintenance.agents.work_order_agent import (
    LLMMaintenanceWorkOrderAgent,
)
from industrial_maintenance.api.app import create_app
from industrial_maintenance.api.routes import MonitorRequest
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
from industrial_maintenance.ml.training import save_model_artifact

_OBSERVATION = {
    "Type": "M",
    "Air temperature [K]": 300.0,
    "Process temperature [K]": 310.0,
    "Rotational speed [rpm]": 1200,
    "Torque [Nm]": 45.0,
    "Tool wear [min]": 100,
    "temperature_difference_k": 10.0,
    "estimated_mechanical_power_w": 5654.866776461628,
}


def _chunk() -> HybridSearchResult:
    return HybridSearchResult(
        chunk_id="sop-spindle-inspection",
        document_id="sop-spindle",
        title="Spindle inspection",
        section="Inspection",
        content="Inspect the spindle housing. Preserve this original text.",
        score=0.82,
        equipment_type="milling_machine",
        document_type="inspection",
        status="active",
        language="en",
        fault_codes=["SIM-ERR-1"],
        synthetic=True,
    )


class _FakeModel:
    def __init__(
        self,
        *,
        probabilities: Sequence[float] = (0.2, 0.8),
        error: Exception | None = None,
    ) -> None:
        self.threshold = 0.5
        self.probabilities = np.asarray([probabilities], dtype=float)
        self.error = error
        self.received_features = []
        self.pipeline = SimpleNamespace(
            named_steps={
                "classifier": SimpleNamespace(classes_=np.asarray([0, 1]))
            }
        )

    def predict_proba(self, features: pd.DataFrame) -> np.ndarray:
        self.received_features.append(features)
        if self.error is not None:
            raise self.error
        return self.probabilities


class _SearchSpy:
    def __init__(
        self,
        records: Sequence[HybridSearchResult] = (),
        *,
        error: Exception | None = None,
    ) -> None:
        self.records = list(records)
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
        return self.records[:top_k]


class _WorkOrderAgentSpy:
    def __init__(self, agent: LLMMaintenanceWorkOrderAgent) -> None:
        self.agent = agent
        self.calls = []

    def create_work_order(
        self,
        prediction: PredictionResult,
        sensor_observations: list[SensorObservation] | None,
        sop_evidence: SOPRetrievalResponse,
    ) -> WorkOrderDraft:
        self.calls.append((prediction, sensor_observations, sop_evidence))
        return self.agent.create_work_order(
            prediction,
            sensor_observations,
            sop_evidence,
        )


class _FailingClient:
    def __init__(self, error: Exception) -> None:
        self.error = error
        self.received_requests: list[WorkOrderLLMRequest] = []

    def generate_structured_output(
        self, request: WorkOrderLLMRequest
    ) -> Mapping[str, object]:
        self.received_requests.append(request)
        raise self.error


def _make_pipeline(
    *,
    probabilities: Sequence[float] = (0.2, 0.8),
    chunks: Sequence[HybridSearchResult] = (),
    model_error: Exception | None = None,
    search_error: Exception | None = None,
    response_override: dict[str, object] | None = None,
    client_error: Exception | None = None,
) -> tuple[
    MaintenancePipeline,
    _SearchSpy,
    _WorkOrderAgentSpy,
    MockWorkOrderLLMClient | _FailingClient,
]:
    model = _FakeModel(probabilities=probabilities, error=model_error)
    search = _SearchSpy(chunks, error=search_error)
    prediction = PredictionResult(
        target="Machine failure",
        label=int(probabilities[1] >= 0.5),
        positive_probability=float(probabilities[1]),
        decision_threshold=0.5,
    )
    observations = MonitorRequest.model_validate(
        _OBSERVATION
    ).sensor_observations()
    evidence = SOPRetrievalResponse(search_query="fixture query", chunks=list(chunks))
    fixture = (
        response_override
        if response_override is not None
        else DeterministicMockWorkOrderAgent()
        .create_work_order(prediction, observations, evidence)
        .model_dump(mode="json")
    )
    client = (
        _FailingClient(client_error)
        if client_error is not None
        else MockWorkOrderLLMClient(fixture)
    )
    work_order_agent = _WorkOrderAgentSpy(LLMMaintenanceWorkOrderAgent(client))
    pipeline = MaintenancePipeline(
        model=model,
        retrieval_service=SOPRetrievalService(search),
        work_order_agent=work_order_agent,
    )
    return pipeline, search, work_order_agent, client


def test_application_starts_without_azure_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for variable in (
        "AZURE_AI_FOUNDRY_ENDPOINT",
        "AZURE_AI_FOUNDRY_PROJECT_NAME",
        "AZURE_AI_FOUNDRY_MODEL_DEPLOYMENT",
        "AZURE_AI_FOUNDRY_API_KEY",
        "AZURE_AI_SEARCH_ENDPOINT",
        "AZURE_AI_SEARCH_API_KEY",
    ):
        monkeypatch.delenv(variable, raising=False)
    pipeline, _, _, _ = _make_pipeline()

    with TestClient(create_app(pipeline)) as client:
        response = client.get("/openapi.json")

    assert response.status_code == 200
    assert "/monitor" in response.json()["paths"]


def test_health_does_not_invoke_prediction_retrieval_or_work_order() -> None:
    model = _FakeModel()
    search = _SearchSpy([_chunk()])
    client_fixture = MockWorkOrderLLMClient({})
    agent = _WorkOrderAgentSpy(LLMMaintenanceWorkOrderAgent(client_fixture))
    pipeline = MaintenancePipeline(
        model=model,
        retrieval_service=SOPRetrievalService(search),
        work_order_agent=agent,
    )

    with TestClient(create_app(pipeline)) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}
    assert model.received_features == []
    assert search.calls == []
    assert agent.calls == []
    assert client_fixture.received_requests == []


def _write_test_artifact(path: Path, threshold: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    model = Pipeline([("classifier", DummyClassifier(strategy="constant", constant=0))])
    features = MonitorRequest.model_validate(_OBSERVATION).feature_frame()
    model.fit(pd.concat([features, features], ignore_index=True), [0, 1])
    save_model_artifact(model, path, threshold=threshold)


def test_default_model_loads_from_current_working_directory(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("INDUSTRIAL_MAINTENANCE_MODEL_ARTIFACT", raising=False)
    monkeypatch.chdir(tmp_path)
    artifact = tmp_path / "reports" / "ml" / "machine_failure_pipeline.joblib"
    _write_test_artifact(artifact, threshold=0.37)

    with TestClient(create_app()) as client:
        response = client.post("/monitor", json=_OBSERVATION)

    assert response.status_code == 200
    assert response.json()["prediction"]["decision_threshold"] == 0.37


def test_environment_model_path_overrides_default(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    default = tmp_path / "reports" / "ml" / "machine_failure_pipeline.joblib"
    override = tmp_path / "override.joblib"
    _write_test_artifact(default, threshold=0.4)
    _write_test_artifact(override, threshold=0.6)
    monkeypatch.setenv("INDUSTRIAL_MAINTENANCE_MODEL_ARTIFACT", str(override))

    with TestClient(create_app()) as client:
        response = client.post("/monitor", json=_OBSERVATION)

    assert response.status_code == 200
    assert response.json()["prediction"]["decision_threshold"] == 0.6


@pytest.mark.parametrize("configured_via", ["environment", "argument"])
def test_missing_explicit_model_fails_fast(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, configured_via: str
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("INDUSTRIAL_MAINTENANCE_MODEL_ARTIFACT", raising=False)
    default = tmp_path / "reports" / "ml" / "machine_failure_pipeline.joblib"
    _write_test_artifact(default, threshold=0.4)
    missing = tmp_path / "missing.joblib"

    if configured_via == "environment":
        monkeypatch.setenv("INDUSTRIAL_MAINTENANCE_MODEL_ARTIFACT", str(missing))

    with pytest.raises(FileNotFoundError, match="missing.joblib"):
        create_app(
            model_artifact_path=missing if configured_via == "argument" else None
        )


def test_missing_default_model_keeps_health_up_and_monitor_unavailable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("INDUSTRIAL_MAINTENANCE_MODEL_ARTIFACT", raising=False)
    monkeypatch.chdir(tmp_path)
    app = create_app()

    with TestClient(app) as client:
        health_response = client.get("/health")
        monitor_response = client.post("/monitor", json=_OBSERVATION)

    assert health_response.status_code == 200
    assert monitor_response.status_code == 503
    assert "model artifact is not available" in monitor_response.json()["detail"]


def test_monitor_normal_prediction_skips_retrieval_and_work_order() -> None:
    pipeline, search, agent, llm_client = _make_pipeline(
        probabilities=(0.8, 0.2),
        chunks=[_chunk()],
    )

    with TestClient(create_app(pipeline)) as client:
        response = client.post("/monitor", json=_OBSERVATION)

    assert response.status_code == 200
    assert response.json() == {
        "prediction": {
            "target": "Machine failure",
            "label": 0,
            "positive_probability": 0.2,
            "decision_threshold": 0.5,
        },
        "work_order_generated": False,
        "retrieval_evidence": None,
        "work_order": None,
    }
    assert search.calls == []
    assert agent.calls == []
    assert llm_client.received_requests == []


def test_monitor_failure_returns_original_evidence_and_unapproved_draft() -> None:
    chunk = _chunk()
    pipeline, search, agent, llm_client = _make_pipeline(chunks=[chunk])

    with TestClient(create_app(pipeline)) as client:
        response = client.post("/monitor", json=_OBSERVATION)

    assert response.status_code == 200
    result = response.json()
    assert result["prediction"]["label"] == 1
    assert result["work_order_generated"] is True
    assert len(search.calls) == 1
    assert len(agent.calls) == 1
    assert len(llm_client.received_requests) == 1
    assert result["retrieval_evidence"]["chunks"] == [
        chunk.model_dump(mode="json")
    ]
    assert result["retrieval_evidence"]["chunks"][0]["content"] == chunk.content
    assert result["work_order"]["status"] == "draft"
    assert result["work_order"]["human_approval_required"] is True
    assert result["work_order"]["model_assessment"] == result["prediction"]
    assert isinstance(
        WorkOrderDraft.model_validate(result["work_order"]),
        WorkOrderDraft,
    )


def test_invalid_observation_returns_http_422() -> None:
    pipeline, search, agent, llm_client = _make_pipeline()
    invalid_observation = {**_OBSERVATION, "Torque [Nm]": "not-a-number"}

    with TestClient(create_app(pipeline)) as client:
        response = client.post("/monitor", json=invalid_observation)

    assert response.status_code == 422
    assert search.calls == []
    assert agent.calls == []
    assert llm_client.received_requests == []


def test_model_failure_returns_generic_http_500() -> None:
    pipeline, search, agent, _ = _make_pipeline(
        model_error=RuntimeError("private model execution details")
    )

    with TestClient(create_app(pipeline), raise_server_exceptions=False) as client:
        response = client.post("/monitor", json=_OBSERVATION)

    assert response.status_code == 500
    assert "private model execution details" not in response.text
    assert search.calls == []
    assert agent.calls == []


def test_retrieval_failure_returns_no_fabricated_evidence_or_work_order() -> None:
    pipeline, search, agent, llm_client = _make_pipeline(
        search_error=RuntimeError("private retrieval details")
    )

    with TestClient(create_app(pipeline), raise_server_exceptions=False) as client:
        response = client.post("/monitor", json=_OBSERVATION)

    assert response.status_code == 500
    assert "private retrieval details" not in response.text
    assert "retrieval_evidence" not in response.text
    assert "work_order" not in response.text
    assert len(search.calls) == 1
    assert agent.calls == []
    assert llm_client.received_requests == []


def test_llm_failure_returns_no_fabricated_work_order() -> None:
    error = WorkOrderLLMExecutionError("private LLM client details")
    pipeline, search, agent, llm_client = _make_pipeline(client_error=error)

    with TestClient(create_app(pipeline), raise_server_exceptions=False) as client:
        response = client.post("/monitor", json=_OBSERVATION)

    assert response.status_code == 500
    assert "private LLM client details" not in response.text
    assert len(search.calls) == 1
    assert len(agent.calls) == 1
    assert len(llm_client.received_requests) == 1


def test_evidence_provenance_failure_is_not_ignored() -> None:
    invented_work_order = (
        DeterministicMockWorkOrderAgent()
        .create_work_order(
            PredictionResult(
                target="Machine failure",
                label=1,
                positive_probability=0.8,
                decision_threshold=0.5,
            ),
            MonitorRequest.model_validate(_OBSERVATION).sensor_observations(),
            SOPRetrievalResponse(search_query="fixture", chunks=[_chunk()]),
        )
        .model_dump(mode="json")
    )
    invented_work_order["evidence_references"] = [
        {
            "document_id": "invented",
            "section": "invented",
            "chunk_id": "invented",
        }
    ]
    pipeline, search, agent, _ = _make_pipeline(
        chunks=[_chunk()],
        response_override=invented_work_order,
    )

    with TestClient(create_app(pipeline), raise_server_exceptions=False) as client:
        response = client.post("/monitor", json=_OBSERVATION)

    assert response.status_code == 500
    assert "evidence not supplied" not in response.text
    assert len(search.calls) == 1
    assert len(agent.calls) == 1


def test_request_features_follow_existing_model_feature_order() -> None:
    request = MonitorRequest.model_validate(_OBSERVATION)

    features = request.feature_frame()

    assert tuple(features.columns) == tuple(FEATURE_NAMES)
    assert features.iloc[0]["product_type"] == "M"
    assert features.iloc[0]["temperature_difference_k"] == 10.0
    assert features.iloc[0]["estimated_mechanical_power_w"] == 5654.866776461628
