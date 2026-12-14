"""Deterministic SOP retrieval service over the hybrid-search contract."""

import math
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictFloat,
    StrictInt,
    StrictStr,
    field_validator,
    model_validator,
)

from industrial_maintenance.knowledge.retrieval import (
    HybridSearchBackend,
    HybridSearchResult,
    MetadataFilters,
)


class SOPPredictionLabel(BaseModel):
    """Positive binary machine-failure prediction required for retrieval."""

    model_config = ConfigDict(extra="forbid", strict=True)

    target: Literal["Machine failure"]
    value: StrictInt

    @field_validator("value")
    @classmethod
    def require_positive_prediction(cls, value: int) -> int:
        if value != 1:
            raise ValueError("SOP retrieval requires Machine failure = 1.")
        return value


class SensorObservation(BaseModel):
    """One named numeric or textual observation supplied by the caller."""

    model_config = ConfigDict(extra="forbid", strict=True)

    name: StrictStr
    value: StrictInt | StrictFloat | StrictStr
    unit: StrictStr | None = None

    @field_validator("name")
    @classmethod
    def require_nonempty_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("observation name must not be empty")
        return value

    @field_validator("unit")
    @classmethod
    def require_nonempty_unit(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("observation unit must not be empty")
        return value

    @field_validator("value")
    @classmethod
    def reject_invalid_value(cls, value: int | float | str) -> int | float | str:
        if isinstance(value, str):
            if not value.strip():
                raise ValueError("observation value must not be empty")
        elif isinstance(value, float) and not math.isfinite(value):
            raise ValueError("numeric observation values must be finite")
        return value


class SOPRetrievalRequest(BaseModel):
    """Validated request for retrieving SOP evidence after a positive prediction."""

    model_config = ConfigDict(extra="forbid", strict=True)

    prediction_label: SOPPredictionLabel
    fault_probability: StrictFloat | None = Field(
        default=None,
        ge=0,
        le=1,
        allow_inf_nan=False,
    )
    sensor_observations: list[SensorObservation] | None = None
    fault_codes: list[StrictStr] | None = None
    filters: MetadataFilters | None = None
    top_k: StrictInt = Field(default=5, gt=0)

    @field_validator("fault_codes")
    @classmethod
    def require_nonempty_fault_codes(
        cls, value: list[str] | None
    ) -> list[str] | None:
        if value is not None and any(not code.strip() for code in value):
            raise ValueError("fault codes must not be empty")
        return value

    @model_validator(mode="after")
    def require_unique_observation_names(self) -> "SOPRetrievalRequest":
        if self.sensor_observations is None:
            return self
        names = [observation.name for observation in self.sensor_observations]
        if len(names) != len(set(names)):
            raise ValueError("sensor observation names must be unique")
        return self


class SOPRetrievalResponse(BaseModel):
    """Search query and original, typed hybrid retrieval results."""

    model_config = ConfigDict(extra="forbid", strict=True)

    search_query: StrictStr
    chunks: list[HybridSearchResult]


class SOPRetrievalService:
    """Construct deterministic retrieval queries and delegate one hybrid search."""

    def __init__(self, backend: HybridSearchBackend) -> None:
        self._backend = backend

    def retrieve(self, request: SOPRetrievalRequest) -> SOPRetrievalResponse:
        """Return unchanged backend results for a validated positive prediction."""
        validated_request = SOPRetrievalRequest.model_validate(request.model_dump())
        query = self._build_query(validated_request)
        filters = self._build_filters(validated_request)
        chunks = self._backend.hybrid_search(
            query,
            top_k=validated_request.top_k,
            filters=filters,
        )
        return SOPRetrievalResponse(search_query=query, chunks=chunks)

    @staticmethod
    def _build_query(request: SOPRetrievalRequest) -> str:
        parts = ["Machine failure=1"]
        if request.fault_probability is not None:
            parts.append(
                f"positive-class probability={request.fault_probability}"
            )

        if request.sensor_observations:
            observations = []
            for observation in sorted(
                request.sensor_observations, key=lambda item: item.name
            ):
                value = f"{observation.name}={observation.value}"
                if observation.unit is not None:
                    value += f" {observation.unit}"
                observations.append(value)
            parts.append("sensor observations: " + ", ".join(observations))

        fault_codes = SOPRetrievalService._fault_codes_for_query(request)
        if fault_codes:
            parts.append("fault codes: " + ", ".join(fault_codes))

        return "; ".join(parts)

    @staticmethod
    def _fault_codes_for_query(request: SOPRetrievalRequest) -> list[str]:
        fault_codes = set(request.fault_codes or [])
        if request.filters is not None and request.filters.fault_codes is not None:
            fault_codes.update(request.filters.fault_codes)
        return sorted(fault_codes)

    @staticmethod
    def _build_filters(request: SOPRetrievalRequest) -> MetadataFilters | None:
        fault_codes = sorted(set(request.fault_codes or []))
        if not fault_codes:
            return request.filters

        filter_values = (
            request.filters.model_dump(exclude_none=True)
            if request.filters is not None
            else {}
        )
        existing_codes = filter_values.get("fault_codes", [])
        filter_values["fault_codes"] = sorted(set(existing_codes) | set(fault_codes))
        return MetadataFilters.model_validate(filter_values)
