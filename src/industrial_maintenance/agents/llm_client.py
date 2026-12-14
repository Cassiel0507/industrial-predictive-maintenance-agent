"""Provider-neutral structured-output contract for work-order generation."""

import json
from collections.abc import Mapping
from typing import Protocol

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictStr,
    ValidationError,
    field_validator,
    model_validator,
)

from industrial_maintenance.agents.pipeline import WorkOrderDraft


class WorkOrderLLMClientError(RuntimeError):
    """Base error for the structured work-order LLM boundary."""


class WorkOrderLLMConfigurationError(WorkOrderLLMClientError):
    """Invalid or incomplete configuration for a future work-order LLM client."""


class WorkOrderLLMExecutionError(WorkOrderLLMClientError):
    """Execution failure reported by a work-order LLM client."""


class InvalidStructuredResponseError(WorkOrderLLMClientError):
    """Response could not be validated against the WorkOrderDraft contract."""


def _work_order_schema() -> dict[str, object]:
    return WorkOrderDraft.model_json_schema()


class WorkOrderLLMRequest(BaseModel):
    """Validated request for schema-constrained work-order output."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    system_instruction: StrictStr = Field(min_length=1)
    user_payload: dict[str, object] = Field(min_length=1)
    schema_name: StrictStr = Field(min_length=1)
    json_schema: dict[str, object] = Field(default_factory=_work_order_schema)

    @field_validator("system_instruction", "schema_name")
    @classmethod
    def require_nonempty_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("value must not be empty")
        return value

    @field_validator("user_payload", "json_schema")
    @classmethod
    def require_json_serializable(
        cls, value: dict[str, object]
    ) -> dict[str, object]:
        try:
            json.dumps(value, allow_nan=False)
        except (TypeError, ValueError) as error:
            raise ValueError("value must be JSON serializable") from error
        return value

    @model_validator(mode="after")
    def require_generated_work_order_schema(self) -> "WorkOrderLLMRequest":
        if self.json_schema != WorkOrderDraft.model_json_schema():
            raise ValueError("json_schema must be generated from WorkOrderDraft")
        return self


class WorkOrderLLMClient(Protocol):
    """Protocol for provider-neutral structured work-order generation."""

    def generate_structured_output(
        self, request: WorkOrderLLMRequest
    ) -> Mapping[str, object]:
        """Return a structured mapping for validation by the business layer."""
        ...


class MockWorkOrderLLMClient:
    """Deterministic fixture client for local structured-output contract tests."""

    def __init__(self, response: Mapping[str, object]) -> None:
        self._response = response
        self.received_requests: list[WorkOrderLLMRequest] = []

    def generate_structured_output(
        self, request: WorkOrderLLMRequest
    ) -> Mapping[str, object]:
        """Record the exact request and return the configured fixture unchanged."""
        if not isinstance(request, WorkOrderLLMRequest):
            raise TypeError("request must be a WorkOrderLLMRequest")
        self.received_requests.append(request)
        return self._response


def validate_work_order_output(
    response: Mapping[str, object],
) -> WorkOrderDraft:
    """Validate structured output with the single WorkOrderDraft contract."""
    try:
        return WorkOrderDraft.model_validate(response)
    except ValidationError as error:
        raise InvalidStructuredResponseError(
            "structured output does not match the WorkOrderDraft contract"
        ) from error
