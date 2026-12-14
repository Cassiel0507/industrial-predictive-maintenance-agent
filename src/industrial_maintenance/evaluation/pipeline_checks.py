"""Offline contract checks that exercise the existing MaintenancePipeline."""

from collections.abc import Mapping, Sequence
from types import SimpleNamespace
from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, StrictStr

from industrial_maintenance.agents.llm_client import (
    InvalidStructuredResponseError,
    MockWorkOrderLLMClient,
    WorkOrderLLMExecutionError,
    WorkOrderLLMRequest,
)
from industrial_maintenance.agents.pipeline import (
    DeterministicMockWorkOrderAgent,
    MaintenancePipeline,
    MaintenancePipelineResponse,
    MaintenanceWorkOrderAgent,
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


class PipelineContractCheck(BaseModel):
    """A completed, mock-backed check of a pipeline branch or failure path."""

    model_config = ConfigDict(extra="forbid", strict=True)

    scenario: StrictStr
    status: Literal["passed"]
    details: StrictStr


class _EvaluationModel:
    def __init__(
        self,
        *,
        probabilities: Sequence[float] = (0.2, 0.8),
        prediction_error: Exception | None = None,
    ) -> None:
        self.threshold = 0.5
        self.pipeline = SimpleNamespace(
            named_steps={"classifier": SimpleNamespace(classes_=np.array([0, 1]))}
        )
        self._probabilities = np.asarray([probabilities], dtype=float)
        self._prediction_error = prediction_error

    def predict_proba(self, features: pd.DataFrame) -> np.ndarray:
        if self._prediction_error is not None:
            raise self._prediction_error
        if len(features) != 1:
            raise AssertionError("evaluation model expects one feature row")
        return self._probabilities


class _EvaluationBackend:
    def __init__(
        self,
        *,
        results: Sequence[HybridSearchResult] = (),
        events: list[str] | None = None,
        error: Exception | None = None,
    ) -> None:
        self.results = list(results)
        self.events = events if events is not None else []
        self.error = error
        self.calls = 0

    def hybrid_search(
        self,
        query: str,
        *,
        top_k: int = 5,
        filters: MetadataFilters | None = None,
    ) -> list[HybridSearchResult]:
        self.calls += 1
        self.events.append("retrieval")
        if self.error is not None:
            raise self.error
        return self.results[:top_k]


class _EvaluationAgent:
    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.calls = 0
        self._agent = DeterministicMockWorkOrderAgent()

    def create_work_order(
        self,
        prediction: PredictionResult,
        sensor_observations: list[SensorObservation] | None,
        sop_evidence: SOPRetrievalResponse,
    ) -> WorkOrderDraft:
        self.calls += 1
        self.events.append("work_order")
        return self._agent.create_work_order(
            prediction,
            sensor_observations,
            sop_evidence,
        )


class _FailingLLMClient:
    def __init__(self) -> None:
        self.calls = 0

    def generate_structured_output(
        self, request: WorkOrderLLMRequest
    ) -> Mapping[str, object]:
        self.calls += 1
        raise WorkOrderLLMExecutionError("offline fixture failure")


class _EvaluationPipeline:
    def __init__(
        self,
        *,
        positive: bool = True,
        results: Sequence[HybridSearchResult] = (),
        backend_error: Exception | None = None,
        model_error: Exception | None = None,
        agent: MaintenanceWorkOrderAgent | None = None,
        events: list[str] | None = None,
    ) -> None:
        self.events = events if events is not None else []
        self.backend = _EvaluationBackend(
            results=results,
            events=self.events,
            error=backend_error,
        )
        self.agent = agent or _EvaluationAgent(self.events)
        model = _EvaluationModel(
            probabilities=(0.2, 0.8) if positive else (0.8, 0.2),
            prediction_error=model_error,
        )
        self.pipeline = MaintenancePipeline(
            model=model,
            retrieval_service=SOPRetrievalService(self.backend),
            work_order_agent=self.agent,
        )

    def run(self) -> MaintenancePipelineResponse:
        features = pd.DataFrame(
            [{name: 0 for name in FEATURE_NAMES}],
            columns=FEATURE_NAMES,
        )
        return self.pipeline.run(features)


def evaluate_pipeline_contracts() -> list[PipelineContractCheck]:
    """Run deterministic, mock-only checks of both branches and error behavior."""
    checks: list[PipelineContractCheck] = []

    negative_agent = _EvaluationAgent([])
    negative = _EvaluationPipeline(
        positive=False,
        results=[_chunk()],
        agent=negative_agent,
    )
    negative_response = negative.run()
    if (
        negative_response.prediction.label != 0
        or negative_response.work_order is not None
        or negative_response.retrieval_response is not None
        or negative.backend.calls != 0
        or negative_agent.calls != 0
    ):
        raise AssertionError("normal prediction invoked maintenance analysis")
    checks.append(
        PipelineContractCheck(
            scenario="normal_prediction",
            status="passed",
            details="Label 0 returned without retrieval or work-order generation.",
        )
    )

    records = [_chunk()]
    events: list[str] = []
    positive = _EvaluationPipeline(results=records, events=events)
    positive_response = positive.run()
    if (
        positive_response.prediction.label != 1
        or positive_response.retrieval_response is None
        or positive_response.retrieval_response.chunks != records
        or positive_response.work_order is None
        or positive_response.work_order.status != "draft"
        or positive_response.work_order.human_approval_required is not True
        or events != ["retrieval", "work_order"]
    ):
        raise AssertionError("failure prediction did not preserve the pipeline order")
    checks.append(
        PipelineContractCheck(
            scenario="failure_prediction",
            status="passed",
            details=(
                "Label 1 retrieved evidence before drafting; evidence was preserved "
                "and the draft remained unapproved."
            ),
        )
    )

    retrieval_failure_agent = _EvaluationAgent([])
    retrieval_failure = _EvaluationPipeline(
        backend_error=RuntimeError("retrieval fixture failure"),
        agent=retrieval_failure_agent,
    )
    _expect_error(retrieval_failure, RuntimeError, "retrieval fixture failure")
    if retrieval_failure_agent.calls != 0:
        raise AssertionError("work-order agent ran after retrieval failure")
    checks.append(
        PipelineContractCheck(
            scenario="retrieval_failure",
            status="passed",
            details="Retrieval failure propagated; no work-order agent was called.",
        )
    )

    failing_client = _FailingLLMClient()
    llm_failure = _EvaluationPipeline(
        agent=LLMMaintenanceWorkOrderAgent(failing_client)
    )
    _expect_error(llm_failure, WorkOrderLLMExecutionError, "offline fixture failure")
    if failing_client.calls != 1:
        raise AssertionError("LLM failure was retried or not invoked")
    checks.append(
        PipelineContractCheck(
            scenario="llm_client_failure",
            status="passed",
            details="LLM client failure propagated without a fallback draft.",
        )
    )

    invalid_client = MockWorkOrderLLMClient({"status": "draft"})
    invalid_output = _EvaluationPipeline(
        agent=LLMMaintenanceWorkOrderAgent(invalid_client)
    )
    _expect_error(invalid_output, InvalidStructuredResponseError, "WorkOrderDraft")
    checks.append(
        PipelineContractCheck(
            scenario="invalid_structured_output",
            status="passed",
            details="Invalid structured output was rejected without a draft.",
        )
    )

    invented_client = MockWorkOrderLLMClient(
        _draft_with_invented_reference(records).model_dump(mode="json")
    )
    invented_reference = _EvaluationPipeline(
        results=records,
        agent=LLMMaintenanceWorkOrderAgent(invented_client),
    )
    _expect_error(invented_reference, ValueError, "evidence not supplied")
    checks.append(
        PipelineContractCheck(
            scenario="invalid_evidence_reference",
            status="passed",
            details="A citation absent from retrieved chunks was rejected.",
        )
    )

    model_failure_agent = _EvaluationAgent([])
    model_failure = _EvaluationPipeline(
        model_error=RuntimeError("model fixture failure"),
        agent=model_failure_agent,
    )
    _expect_error(model_failure, RuntimeError, "model fixture failure")
    if model_failure.backend.calls != 0 or model_failure_agent.calls != 0:
        raise AssertionError("downstream components ran after model failure")
    checks.append(
        PipelineContractCheck(
            scenario="model_prediction_failure",
            status="passed",
            details="Model failure propagated before retrieval or agent execution.",
        )
    )
    return checks


def _chunk() -> HybridSearchResult:
    return HybridSearchResult(
        chunk_id="SOP-001-C0001",
        document_id="SOP-001",
        title="Spindle Overheating",
        section="Troubleshooting Procedure",
        content="Never bypass an interlock. Record the original thermal alarm.",
        score=0.8,
        fault_codes=["ERR-101"],
        synthetic=True,
    )


def _draft_with_invented_reference(
    records: Sequence[HybridSearchResult],
) -> WorkOrderDraft:
    prediction = PredictionResult(
        target="Machine failure",
        label=1,
        positive_probability=0.8,
        decision_threshold=0.5,
    )
    evidence = SOPRetrievalResponse(search_query="fixture", chunks=list(records))
    draft = DeterministicMockWorkOrderAgent().create_work_order(
        prediction,
        None,
        evidence,
    )
    payload = draft.model_dump(mode="python")
    payload["evidence_references"] = [
        {
            "document_id": "SOP-999",
            "section": "invented",
            "chunk_id": "missing-chunk",
        }
    ]
    return WorkOrderDraft.model_validate(payload)


def _expect_error(
    evaluation_pipeline: _EvaluationPipeline,
    error_type: type[Exception],
    expected_message: str,
) -> None:
    try:
        evaluation_pipeline.run()
    except error_type as error:
        if expected_message not in str(error):
            raise AssertionError(
                f"expected error to contain {expected_message!r}, got {error!r}"
            ) from error
    else:
        raise AssertionError(f"expected {error_type.__name__} was not raised")
