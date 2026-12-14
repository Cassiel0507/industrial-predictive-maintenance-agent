"""Azure Foundry Responses API adapter for structured work-order generation."""

import json
from collections.abc import Mapping
from urllib.parse import urlsplit, urlunsplit

from openai import OpenAI

from industrial_maintenance.agents.llm_client import (
    InvalidStructuredResponseError,
    WorkOrderLLMConfigurationError,
    WorkOrderLLMExecutionError,
    WorkOrderLLMRequest,
)
from industrial_maintenance.config import AzureAIFoundrySettings

_UNSUPPORTED_SCHEMA_KEYWORDS = {"minLength", "minItems", "minimum", "maximum"}


def _base_url(endpoint: str) -> str:
    parsed = urlsplit(endpoint)
    if parsed.query or parsed.fragment:
        raise WorkOrderLLMConfigurationError(
            "Azure Foundry endpoint must not contain a query or fragment"
        )
    if parsed.path.rstrip("/") not in ("", "/openai/v1", "/openai/v1/responses"):
        raise WorkOrderLLMConfigurationError(
            "Azure Foundry endpoint must be a resource URL or an OpenAI v1 URL"
        )
    return urlunsplit((parsed.scheme, parsed.netloc, "/openai/v1/", "", ""))


def _azure_schema(value: object) -> object:
    """Translate the existing contract to Azure's structured-output subset."""
    if isinstance(value, list):
        return [_azure_schema(item) for item in value]
    if isinstance(value, dict):
        result = {
            key: _azure_schema(item)
            for key, item in value.items()
            if key not in _UNSUPPORTED_SCHEMA_KEYWORDS and key != "const"
        }
        if "const" in value:
            result["enum"] = [value["const"]]
        return result
    return value


class AzureFoundryWorkOrderLLMClient:
    """Generate structured work orders through Azure Foundry Responses API."""

    def __init__(self, settings: AzureAIFoundrySettings) -> None:
        if settings.azure_auth_mode != "api_key":
            raise WorkOrderLLMConfigurationError(
                "Azure Foundry work-order client requires AZURE_AUTH_MODE=api_key"
            )
        if (
            settings.azure_ai_foundry_endpoint is None
            or settings.azure_ai_foundry_model_deployment is None
            or settings.azure_ai_foundry_api_key is None
        ):
            raise WorkOrderLLMConfigurationError(
                "Configure the Azure Foundry endpoint, model deployment, and API key"
            )
        self._deployment = settings.azure_ai_foundry_model_deployment
        self._client = OpenAI(
            base_url=_base_url(settings.azure_ai_foundry_endpoint),
            api_key=settings.azure_ai_foundry_api_key.get_secret_value(),
        )
        if not hasattr(self._client, "responses"):
            raise WorkOrderLLMConfigurationError(
                "The installed OpenAI SDK does not support the Responses API"
            )

    def generate_structured_output(
        self, request: WorkOrderLLMRequest
    ) -> Mapping[str, object]:
        """Return a structured response for the existing business-layer validation."""
        if not isinstance(request, WorkOrderLLMRequest):
            raise TypeError("request must be a WorkOrderLLMRequest")
        schema = _azure_schema(request.json_schema)
        if not isinstance(schema, dict):
            raise WorkOrderLLMConfigurationError("Work-order schema must be an object")

        response = self._client.responses.create(
            model=self._deployment,
            instructions=request.system_instruction,
            input=json.dumps(request.user_payload, allow_nan=False),
            text={
                "format": {
                    "type": "json_schema",
                    "name": request.schema_name,
                    "schema": schema,
                    "strict": True,
                }
            },
        )
        if response.status != "completed":
            raise WorkOrderLLMExecutionError(
                f"Azure Foundry response did not complete: {response.status}"
            )

        texts: list[str] = []
        for item in response.output:
            if item.type != "message":
                continue
            if item.status != "completed":
                raise WorkOrderLLMExecutionError(
                    "Azure Foundry returned an incomplete output message"
                )
            for content in item.content:
                if content.type == "refusal":
                    raise WorkOrderLLMExecutionError(
                        "Azure Foundry refused the request"
                    )
                if content.type == "output_text":
                    texts.append(content.text)
        if len(texts) != 1 or not texts[0].strip():
            raise InvalidStructuredResponseError(
                "Azure Foundry response must contain one structured output"
            )
        try:
            result = json.loads(texts[0])
        except json.JSONDecodeError as error:
            raise InvalidStructuredResponseError(
                "Azure Foundry returned invalid JSON"
            ) from error
        if not isinstance(result, dict):
            raise InvalidStructuredResponseError(
                "Azure Foundry structured output must be a JSON object"
            )
        return result
