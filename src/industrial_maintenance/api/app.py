"""FastAPI application factory for the local maintenance pipeline."""

import os
from pathlib import Path

from fastapi import FastAPI

from industrial_maintenance.agents.pipeline import (
    DeterministicMockWorkOrderAgent,
    MaintenancePipeline,
    MaintenanceWorkOrderAgent,
)
from industrial_maintenance.api.routes import create_monitor_router
from industrial_maintenance.config import ApplicationSettings, AzureSearchSettings
from industrial_maintenance.knowledge.retrieval import (
    HybridSearchBackend,
    MockHybridSearchBackend,
)
from industrial_maintenance.knowledge.sop_retrieval import SOPRetrievalService
from industrial_maintenance.ml.training import load_model_artifact

_DEFAULT_MODEL_ARTIFACT = Path("reports") / "ml" / "machine_failure_pipeline.joblib"
_MODEL_ARTIFACT_ENV = "INDUSTRIAL_MAINTENANCE_MODEL_ARTIFACT"


def create_app(
    pipeline: MaintenancePipeline | None = None,
    *,
    model_artifact_path: str | Path | None = None,
) -> FastAPI:
    """Create the API around an injected Pipeline or an existing local artifact."""
    settings = ApplicationSettings.from_environment()
    if pipeline is not None and model_artifact_path is not None:
        raise ValueError("provide either a Pipeline or a model artifact path, not both")

    if pipeline is None:
        backend = _create_retrieval_backend(settings)
        agent = _create_work_order_agent(settings)
        pipeline = _load_local_pipeline(model_artifact_path, backend, agent)

    app = FastAPI(
        title="Industrial Predictive Maintenance API",
        description="Local REST interface for one-observation maintenance analysis.",
        version="0.1.0",
    )
    app.include_router(create_monitor_router(pipeline))
    return app


def _load_local_pipeline(
    model_artifact_path: str | Path | None,
    backend: HybridSearchBackend,
    work_order_agent: MaintenanceWorkOrderAgent,
) -> MaintenancePipeline | None:
    if model_artifact_path is not None:
        artifact_path = Path(model_artifact_path)
        required = True
    elif os.environ.get(_MODEL_ARTIFACT_ENV):
        artifact_path = Path(os.environ[_MODEL_ARTIFACT_ENV])
        required = True
    else:
        artifact_path = Path.cwd() / _DEFAULT_MODEL_ARTIFACT
        required = False

    if not artifact_path.is_file():
        if required:
            raise FileNotFoundError(
                f"Machine-failure model artifact not found: {artifact_path}"
            )
        return None

    model = load_model_artifact(artifact_path)
    retrieval_service = SOPRetrievalService(backend)
    return MaintenancePipeline(
        model=model,
        retrieval_service=retrieval_service,
        work_order_agent=work_order_agent,
    )


def _create_retrieval_backend(
    settings: ApplicationSettings,
) -> HybridSearchBackend:
    if settings.sop_retrieval_backend == "mock":
        return MockHybridSearchBackend([])
    if settings.sop_retrieval_backend == "azure":
        from industrial_maintenance.knowledge.azure_search_backend import (
            AzureSearchBackend,
        )

        return AzureSearchBackend(AzureSearchSettings.from_environment())
    raise ValueError(
        f"Unsupported SOP retrieval backend: {settings.sop_retrieval_backend}"
    )


def _create_work_order_agent(
    settings: ApplicationSettings,
) -> MaintenanceWorkOrderAgent:
    if settings.work_order_llm_backend == "mock":
        return DeterministicMockWorkOrderAgent()
    if settings.work_order_llm_backend == "azure_foundry":
        from industrial_maintenance.agents.azure_foundry_client import (
            AzureFoundryWorkOrderLLMClient,
        )
        from industrial_maintenance.agents.work_order_agent import (
            LLMMaintenanceWorkOrderAgent,
        )
        from industrial_maintenance.config import AzureAIFoundrySettings

        return LLMMaintenanceWorkOrderAgent(
            AzureFoundryWorkOrderLLMClient(AzureAIFoundrySettings.from_environment())
        )
    raise ValueError(
        f"Unsupported work-order LLM backend: {settings.work_order_llm_backend}"
    )


app = create_app()
