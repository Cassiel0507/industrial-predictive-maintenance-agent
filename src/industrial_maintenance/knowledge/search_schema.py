"""Declarative Azure AI Search index schema for SOP hybrid retrieval."""

from typing import Any

from industrial_maintenance.config import AzureSearchSettings

_VECTOR_PROFILE = "sop-vector-profile"
_VECTOR_ALGORITHM = "sop-hnsw"
_VECTORER = "sop-azure-openai-vectorizer"


def build_search_index_schema(settings: AzureSearchSettings) -> dict[str, Any]:
    """Build a JSON-compatible index definition using configured vectorization.

    The builder does not create an index, contact Azure, or generate vectors.
    """
    required_settings = {
        "azure_ai_search_index_name": settings.azure_ai_search_index_name,
        "azure_openai_endpoint": settings.azure_openai_endpoint,
        "azure_openai_embedding_deployment": (
            settings.azure_openai_embedding_deployment
        ),
    }
    missing_settings = [
        name for name, value in required_settings.items() if value is None
    ]
    if missing_settings:
        missing = ", ".join(missing_settings)
        raise ValueError(
            "Cannot build the Azure AI Search index schema; configure: "
            f"{missing}."
        )

    azure_openai_parameters = {
        "resourceUri": settings.azure_openai_endpoint.rstrip("/"),
        "deploymentId": settings.azure_openai_embedding_deployment,
        "modelName": settings.azure_openai_embedding_model,
    }
    if settings.azure_openai_api_key is not None:
        azure_openai_parameters["apiKey"] = (
            settings.azure_openai_api_key.get_secret_value()
        )

    return {
        "name": settings.azure_ai_search_index_name,
        "fields": [
            {
                "name": "chunk_id",
                "type": "Edm.String",
                "key": True,
                "filterable": True,
                "retrievable": True,
            },
            {
                "name": "document_id",
                "type": "Edm.String",
                "searchable": True,
                "filterable": True,
                "retrievable": True,
            },
            {
                "name": "title",
                "type": "Edm.String",
                "searchable": True,
                "filterable": True,
                "retrievable": True,
            },
            {
                "name": "document_type",
                "type": "Edm.String",
                "searchable": True,
                "filterable": True,
                "retrievable": True,
            },
            {
                "name": "equipment_type",
                "type": "Edm.String",
                "searchable": True,
                "filterable": True,
                "retrievable": True,
            },
            {
                "name": "section",
                "type": "Edm.String",
                "searchable": True,
                "filterable": True,
                "retrievable": True,
            },
            {
                "name": "chunk_index",
                "type": "Edm.Int32",
                "filterable": True,
                "sortable": True,
                "retrievable": True,
            },
            {
                "name": "content",
                "type": "Edm.String",
                "searchable": True,
                "retrievable": True,
            },
            {
                "name": "fault_codes",
                "type": "Collection(Edm.String)",
                "searchable": True,
                "filterable": True,
                "retrievable": True,
            },
            {
                "name": "keywords",
                "type": "Collection(Edm.String)",
                "searchable": True,
                "filterable": True,
                "retrievable": True,
            },
            {
                "name": "revision",
                "type": "Edm.String",
                "filterable": True,
                "retrievable": True,
            },
            {
                "name": "status",
                "type": "Edm.String",
                "filterable": True,
                "retrievable": True,
            },
            {
                "name": "language",
                "type": "Edm.String",
                "filterable": True,
                "retrievable": True,
            },
            {
                "name": "synthetic",
                "type": "Edm.Boolean",
                "filterable": True,
                "retrievable": True,
            },
            {
                "name": "source_path",
                "type": "Edm.String",
                "retrievable": True,
            },
            {
                "name": "content_vector",
                "type": "Collection(Edm.Single)",
                "searchable": True,
                "retrievable": False,
                "dimensions": settings.azure_openai_embedding_dimensions,
                "vectorSearchProfile": _VECTOR_PROFILE,
            },
        ],
        "vectorSearch": {
            "algorithms": [
                {
                    "name": _VECTOR_ALGORITHM,
                    "kind": "hnsw",
                    "hnswParameters": {"metric": "cosine"},
                }
            ],
            "profiles": [
                {
                    "name": _VECTOR_PROFILE,
                    "algorithm": _VECTOR_ALGORITHM,
                    "vectorizer": _VECTORER,
                }
            ],
            "vectorizers": [
                {
                    "name": _VECTORER,
                    "kind": "azureOpenAI",
                    "azureOpenAIParameters": azure_openai_parameters,
                }
            ],
        },
    }
