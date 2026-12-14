"""Offline tests for the declarative Azure AI Search index schema."""

import json

import pytest

from industrial_maintenance.config import AzureSearchSettings
from industrial_maintenance.knowledge.search_schema import (
    build_search_index_schema,
)


def _configured_settings() -> AzureSearchSettings:
    return AzureSearchSettings(
        azure_ai_search_index_name="maintenance-sop-chunks",
        azure_openai_endpoint="https://example.openai.azure.com/",
        azure_openai_embedding_deployment="sop-embeddings",
    )


def test_search_schema_defines_hnsw_integrated_vectorization_and_metadata() -> None:
    schema = build_search_index_schema(_configured_settings())
    fields = {field["name"]: field for field in schema["fields"]}

    assert schema["name"] == "maintenance-sop-chunks"
    assert fields["content_vector"]["type"] == "Collection(Edm.Single)"
    assert fields["content_vector"]["dimensions"] == 1536
    assert fields["content_vector"]["searchable"] is True
    assert fields["content_vector"]["retrievable"] is False
    assert fields["content_vector"]["vectorSearchProfile"] == "sop-vector-profile"
    assert fields["fault_codes"]["filterable"] is True
    assert fields["keywords"]["searchable"] is True
    assert fields["synthetic"]["type"] == "Edm.Boolean"

    vector_search = schema["vectorSearch"]
    assert vector_search["algorithms"][0]["kind"] == "hnsw"
    assert vector_search["algorithms"][0]["hnswParameters"]["metric"] == "cosine"
    assert vector_search["profiles"][0]["algorithm"] == "sop-hnsw"
    assert vector_search["profiles"][0]["vectorizer"] == (
        "sop-azure-openai-vectorizer"
    )
    vectorizer = vector_search["vectorizers"][0]
    assert vectorizer["kind"] == "azureOpenAI"
    assert vectorizer["azureOpenAIParameters"] == {
        "resourceUri": "https://example.openai.azure.com",
        "deploymentId": "sop-embeddings",
        "modelName": "text-embedding-3-small",
    }
    assert "semantic" not in schema
    assert "apiKey" not in vectorizer["azureOpenAIParameters"]
    json.dumps(schema)


def test_schema_requires_only_values_needed_to_define_the_index() -> None:
    with pytest.raises(ValueError, match="azure_ai_search_index_name"):
        build_search_index_schema(AzureSearchSettings())


def test_schema_embeds_an_overridden_supported_dimension() -> None:
    settings = _configured_settings().model_copy(
        update={"azure_openai_embedding_dimensions": 1024}
    )

    schema = build_search_index_schema(settings)

    assert schema["fields"][-1]["dimensions"] == 1024
