"""HTTP routes and request/response contracts for local monitoring."""

from typing import Literal

import pandas as pd
from fastapi import APIRouter, HTTPException
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
    field_validator,
)

from industrial_maintenance.agents.pipeline import (
    MaintenancePipeline,
    MaintenancePipelineResponse,
    PredictionResult,
    WorkOrderDraft,
)
from industrial_maintenance.knowledge.sop_retrieval import (
    SensorObservation,
    SOPRetrievalResponse,
)
from industrial_maintenance.ml.dataset import FEATURE_NAMES

_NumericInput = StrictInt | StrictFloat
_OBSERVED_SENSOR_FIELDS = (
    ("air_temperature_k", "K"),
    ("process_temperature_k", "K"),
    ("rotational_speed_rpm", "rpm"),
    ("torque_nm", "Nm"),
    ("tool_wear_min", "min"),
)


class MonitorRequest(BaseModel):
    """One validated observation with the exact model feature set."""

    model_config = ConfigDict(extra="forbid", strict=True)

    product_type: StrictStr = Field(alias="Type", min_length=1)
    air_temperature_k: _NumericInput = Field(
        alias="Air temperature [K]",
        allow_inf_nan=False,
    )
    process_temperature_k: _NumericInput = Field(
        alias="Process temperature [K]",
        allow_inf_nan=False,
    )
    rotational_speed_rpm: _NumericInput = Field(
        alias="Rotational speed [rpm]",
        allow_inf_nan=False,
    )
    torque_nm: _NumericInput = Field(alias="Torque [Nm]", allow_inf_nan=False)
    tool_wear_min: _NumericInput = Field(alias="Tool wear [min]", allow_inf_nan=False)
    temperature_difference_k: _NumericInput = Field(allow_inf_nan=False)
    estimated_mechanical_power_w: _NumericInput = Field(allow_inf_nan=False)

    @field_validator("product_type")
    @classmethod
    def reject_blank_product_type(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Type must not be empty")
        return value

    def feature_frame(self) -> pd.DataFrame:
        """Return the input values in the existing model feature order."""
        feature_values = self.model_dump()
        if tuple(feature_values) != tuple(FEATURE_NAMES):
            raise RuntimeError("monitor request fields do not match FEATURE_NAMES")
        return pd.DataFrame([feature_values], columns=FEATURE_NAMES)

    def sensor_observations(self) -> list[SensorObservation]:
        """Map supplied raw sensor readings to the Pipeline observation contract."""
        values = self.model_dump()
        return [
            SensorObservation(name=name, value=values[name], unit=unit)
            for name, unit in _OBSERVED_SENSOR_FIELDS
        ]


class MonitorResponse(BaseModel):
    """Prediction and optional retrieved evidence and unapproved work order."""

    model_config = ConfigDict(extra="forbid", strict=True)

    prediction: PredictionResult
    work_order_generated: StrictBool
    retrieval_evidence: SOPRetrievalResponse | None
    work_order: WorkOrderDraft | None

    @classmethod
    def from_pipeline_result(
        cls, result: MaintenancePipelineResponse
    ) -> "MonitorResponse":
        """Map existing Pipeline output without rewriting nested evidence."""
        return cls(
            prediction=result.prediction,
            work_order_generated=result.work_order is not None,
            retrieval_evidence=result.retrieval_response,
            work_order=result.work_order,
        )


class HealthResponse(BaseModel):
    """Process-level health response, independent of model readiness."""

    model_config = ConfigDict(extra="forbid", strict=True)

    status: Literal["healthy"]


def create_monitor_router(
    pipeline: MaintenancePipeline | None,
) -> APIRouter:
    """Create the monitor route around an explicitly injected Pipeline."""
    router = APIRouter()

    @router.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(status="healthy")

    @router.post("/monitor", response_model=MonitorResponse)
    def monitor(observation: MonitorRequest) -> MonitorResponse:
        if pipeline is None:
            raise HTTPException(
                status_code=503,
                detail=(
                    "The local model artifact is not available. Configure an "
                    "existing machine-failure model artifact before monitoring."
                ),
            )
        result = pipeline.run(
            observation.feature_frame(),
            sensor_observations=observation.sensor_observations(),
        )
        return MonitorResponse.from_pipeline_result(result)

    return router
