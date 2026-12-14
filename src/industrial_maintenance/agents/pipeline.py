"""Local orchestration for one-observation maintenance analysis."""

from collections.abc import Mapping, Sequence
from typing import Any, Literal, Protocol

import numpy as np
import pandas as pd
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
    TypeAdapter,
    model_validator,
)

from industrial_maintenance.knowledge.retrieval import HybridSearchResult
from industrial_maintenance.knowledge.sop_retrieval import (
    SensorObservation,
    SOPPredictionLabel,
    SOPRetrievalRequest,
    SOPRetrievalResponse,
    SOPRetrievalService,
)
from industrial_maintenance.ml.dataset import FEATURE_NAMES

_SENSOR_OBSERVATIONS_ADAPTER = TypeAdapter(list[SensorObservation])


class ModelArtifact(Protocol):
    """Inference surface provided by the already-loaded model artifact."""

    threshold: float
    pipeline: Any

    def predict_proba(self, features: pd.DataFrame) -> np.ndarray:
        """Return probabilities in the classifier's ``classes_`` order."""
        ...

class PredictionResult(BaseModel):
    """Validated machine-failure prediction, separate from physical diagnosis."""

    model_config = ConfigDict(extra="forbid", strict=True)

    target: Literal["Machine failure"]
    label: StrictInt
    positive_probability: StrictFloat = Field(
        ge=0,
        le=1,
        allow_inf_nan=False,
    )
    decision_threshold: StrictFloat = Field(
        ge=0,
        le=1,
        allow_inf_nan=False,
    )

    @model_validator(mode="after")
    def require_label_consistent_with_threshold(self) -> "PredictionResult":
        if self.label not in (0, 1):
            raise ValueError("prediction label must be 0 or 1")
        expected_label = int(self.positive_probability >= self.decision_threshold)
        if self.label != expected_label:
            raise ValueError(
                "prediction label must match the positive probability and "
                "decision threshold"
            )
        return self


class EvidenceReference(BaseModel):
    """Traceable pointer to one supplied SOP chunk."""

    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)

    document_id: StrictStr = Field(min_length=1)
    section: StrictStr = Field(min_length=1)
    chunk_id: StrictStr = Field(min_length=1)


class PossibleCause(BaseModel):
    """Cause hypothesis that is explicitly not a verified diagnosis."""

    model_config = ConfigDict(extra="forbid", strict=True)

    description: StrictStr = Field(min_length=1)
    status: Literal["unverified"]
    evidence_references: list[EvidenceReference] = Field(min_length=1)


class EvidenceGroundedRecommendation(BaseModel):
    """Proposed action requiring at least one supplied SOP reference."""

    model_config = ConfigDict(extra="forbid", strict=True)

    recommendation: StrictStr = Field(min_length=1)
    evidence_references: list[EvidenceReference] = Field(min_length=1)


class WorkOrderDraft(BaseModel):
    """Validated, unapproved work-order draft returned by the agent interface."""

    model_config = ConfigDict(extra="forbid", strict=True)

    status: Literal["draft"]
    fault_summary: StrictStr = Field(min_length=1)
    model_assessment: PredictionResult
    observed_facts: list[StrictStr]
    possible_causes: list[PossibleCause]
    recommended_inspection_steps: list[EvidenceGroundedRecommendation]
    recommended_corrective_actions: list[EvidenceGroundedRecommendation]
    evidence_references: list[EvidenceReference]
    human_approval_required: Literal[True]
    limitations: list[StrictStr]


class MaintenanceWorkOrderAgent(Protocol):
    """Interface for creating a structured work-order draft from supplied evidence."""

    def create_work_order(
        self,
        prediction: PredictionResult,
        sensor_observations: list[SensorObservation] | None,
        sop_evidence: SOPRetrievalResponse,
    ) -> WorkOrderDraft | Mapping[str, object]:
        """Return a structured draft; implementations must not approve or execute."""
        ...


class DeterministicMockWorkOrderAgent:
    """Conservative local contract mock; it does not interpret or invent procedures."""

    def create_work_order(
        self,
        prediction: PredictionResult,
        sensor_observations: list[SensorObservation] | None,
        sop_evidence: SOPRetrievalResponse,
    ) -> WorkOrderDraft:
        """Create a factual draft without generating causes or maintenance steps."""
        observed_facts = [
            _format_observation(observation)
            for observation in sensor_observations or []
        ]
        evidence_references = [
            _evidence_reference(chunk) for chunk in sop_evidence.chunks
        ]
        limitations = []
        if not sop_evidence.chunks:
            limitations.append(
                "No SOP evidence was retrieved; no SOP-based recommendations "
                "are available."
            )
        else:
            limitations.append(
                "The deterministic mock does not interpret SOP passages or "
                "generate maintenance recommendations."
            )
        if not sensor_observations:
            limitations.append("No sensor observations were supplied.")

        probability = prediction.positive_probability
        fault_summary = (
            f"The model predicted Machine failure with positive-class probability "
            f"{probability}. This prediction does not prove a physical fault or "
            "root cause."
        )
        return WorkOrderDraft(
            status="draft",
            fault_summary=fault_summary,
            model_assessment=prediction,
            observed_facts=observed_facts,
            possible_causes=[],
            recommended_inspection_steps=[],
            recommended_corrective_actions=[],
            evidence_references=evidence_references,
            human_approval_required=True,
            limitations=limitations,
        )


class MaintenancePipelineResponse(BaseModel):
    """Prediction and optional maintenance analysis for one observation."""

    model_config = ConfigDict(extra="forbid", strict=True)

    prediction: PredictionResult
    maintenance_analysis_triggered: StrictBool
    retrieval_response: SOPRetrievalResponse | None = None
    work_order: WorkOrderDraft | None = None

    @model_validator(mode="after")
    def require_branch_consistency(self) -> "MaintenancePipelineResponse":
        if self.prediction.label == 0:
            if (
                self.maintenance_analysis_triggered
                or self.retrieval_response is not None
                or self.work_order is not None
            ):
                raise ValueError(
                    "negative predictions must not include maintenance analysis"
                )
        elif (
            not self.maintenance_analysis_triggered
            or self.retrieval_response is None
            or self.work_order is None
        ):
            raise ValueError(
                "positive predictions require retrieval and a work-order draft"
            )
        return self


class MaintenancePipeline:
    """Coordinate model inference, SOP retrieval, and local or injected agent."""

    def __init__(
        self,
        model: ModelArtifact,
        retrieval_service: SOPRetrievalService,
        work_order_agent: MaintenanceWorkOrderAgent,
    ) -> None:
        self._model = model
        self._retrieval_service = retrieval_service
        self._work_order_agent = work_order_agent

    def run(
        self,
        features: pd.DataFrame,
        *,
        sensor_observations: Sequence[
            SensorObservation | Mapping[str, object]
        ]
        | None = None,
        fault_codes: list[str] | None = None,
        top_k: int | None = None,
    ) -> MaintenancePipelineResponse:
        """Run one observation, retrieving and drafting only for a positive label."""
        self._validate_features(features)
        observations = _validate_sensor_observations(sensor_observations)
        _validate_top_k(top_k)

        prediction = self._predict(features)
        if prediction.label == 0:
            return MaintenancePipelineResponse(
                prediction=prediction,
                maintenance_analysis_triggered=False,
            )

        retrieval_request_values: dict[str, object] = {
            "prediction_label": SOPPredictionLabel(
                target="Machine failure",
                value=1,
            ),
            "fault_probability": prediction.positive_probability,
            "sensor_observations": observations,
            "fault_codes": fault_codes,
        }
        if top_k is not None:
            retrieval_request_values["top_k"] = top_k
        retrieval_request = SOPRetrievalRequest.model_validate(
            retrieval_request_values
        )
        retrieval_response = self._retrieval_service.retrieve(retrieval_request)

        raw_draft = self._work_order_agent.create_work_order(
            prediction,
            observations,
            retrieval_response,
        )
        work_order = _validate_work_order_draft(raw_draft, retrieval_response)
        if work_order.model_assessment != prediction:
            raise ValueError(
                "work-order model assessment must match the pipeline prediction"
            )
        return MaintenancePipelineResponse(
            prediction=prediction,
            maintenance_analysis_triggered=True,
            retrieval_response=retrieval_response,
            work_order=work_order,
        )

    def _predict(self, features: pd.DataFrame) -> PredictionResult:
        classifier = _get_classifier(self._model)
        classes = np.asarray(classifier.classes_)
        if (
            classes.ndim != 1
            or classes.size != 2
            or classes.dtype.kind not in "iu"
            or set(classes.tolist()) != {0, 1}
        ):
            raise ValueError("model classifier classes must be exactly 0 and 1")

        positive_indices = np.flatnonzero(classes == 1)
        probabilities = np.asarray(self._model.predict_proba(features), dtype=float)
        if probabilities.shape != (1, classes.size):
            raise ValueError(
                "model probabilities must have one row and one column per class"
            )
        if not np.isfinite(probabilities).all() or (
            (probabilities < 0) | (probabilities > 1)
        ).any():
            raise ValueError("model probabilities must be finite values in [0, 1]")
        positive_probability = float(probabilities[0, int(positive_indices[0])])
        threshold = self._model.threshold
        label = int(positive_probability >= threshold)

        return PredictionResult(
            target="Machine failure",
            label=label,
            positive_probability=positive_probability,
            decision_threshold=threshold,
        )

    @staticmethod
    def _validate_features(features: pd.DataFrame) -> None:
        if not isinstance(features, pd.DataFrame):
            raise TypeError("features must be a pandas DataFrame")
        if len(features) != 1:
            raise ValueError("features must contain exactly one observation")
        if tuple(features.columns) != tuple(FEATURE_NAMES):
            raise ValueError(
                "feature columns must exactly match FEATURE_NAMES in order: "
                + ", ".join(FEATURE_NAMES)
            )


def _get_classifier(model: ModelArtifact) -> Any:
    try:
        return model.pipeline.named_steps["classifier"]
    except (AttributeError, KeyError, TypeError) as error:
        raise ValueError(
            "model artifact must expose classifier classes through "
            "pipeline.named_steps['classifier'].classes_"
        ) from error


def _validate_sensor_observations(
    sensor_observations: Sequence[
        SensorObservation | Mapping[str, object]
    ]
    | None,
) -> list[SensorObservation] | None:
    if sensor_observations is None:
        return None
    validated = _SENSOR_OBSERVATIONS_ADAPTER.validate_python(
        list(sensor_observations)
    )
    names = [observation.name for observation in validated]
    if len(names) != len(set(names)):
        raise ValueError("sensor observation names must be unique")
    return validated


def _validate_top_k(top_k: int | None) -> None:
    if top_k is not None and (
        isinstance(top_k, bool) or not isinstance(top_k, int) or top_k < 1
    ):
        raise ValueError("top_k must be a positive integer")


def _validate_work_order_draft(
    raw_draft: WorkOrderDraft | Mapping[str, object],
    retrieval_response: SOPRetrievalResponse,
) -> WorkOrderDraft:
    draft_payload = (
        raw_draft.model_dump()
        if isinstance(raw_draft, WorkOrderDraft)
        else raw_draft
    )
    draft = WorkOrderDraft.model_validate(draft_payload)
    validate_work_order_evidence_provenance(draft, retrieval_response)
    return draft


def validate_work_order_evidence_provenance(
    draft: WorkOrderDraft,
    retrieval_response: SOPRetrievalResponse,
) -> None:
    """Require every work-order citation to resolve to supplied SOP evidence."""
    supplied_references = {
        _reference_key(_evidence_reference(chunk))
        for chunk in retrieval_response.chunks
    }
    proposed_references = list(draft.evidence_references)
    for possible_cause in draft.possible_causes:
        proposed_references.extend(possible_cause.evidence_references)
    for recommendation in (
        *draft.recommended_inspection_steps,
        *draft.recommended_corrective_actions,
    ):
        proposed_references.extend(recommendation.evidence_references)

    invented_references = [
        reference
        for reference in proposed_references
        if _reference_key(reference) not in supplied_references
    ]
    if invented_references:
        raise ValueError("work-order draft references evidence not supplied")


def _evidence_reference(chunk: HybridSearchResult) -> EvidenceReference:
    return EvidenceReference(
        document_id=chunk.document_id,
        section=chunk.section,
        chunk_id=chunk.chunk_id,
    )


def _reference_key(reference: EvidenceReference) -> tuple[str, str, str]:
    return (reference.document_id, reference.section, reference.chunk_id)


def _format_observation(observation: SensorObservation) -> str:
    value = f"{observation.name}={observation.value}"
    if observation.unit is not None:
        value += f" {observation.unit}"
    return value
