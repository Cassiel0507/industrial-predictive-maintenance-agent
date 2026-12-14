"""Offline tests for Azure AI Search resource configuration."""

import json
from pathlib import Path
from unittest.mock import patch

from azure.search.documents.indexes.models import SearchIndexerDataSourceConnection

from industrial_maintenance.config import AzureSearchSettings
from industrial_maintenance.knowledge.search_schema import (
    build_search_index_schema,
)
from scripts import configure_azure_search as provisioning


def _configured_settings() -> AzureSearchSettings:
    return AzureSearchSettings(
        azure_ai_search_endpoint="https://example.search.windows.net",
        azure_ai_search_index_name="maintenance-sop-chunks",
        azure_ai_search_api_key="search-admin-key-for-tests",
        azure_openai_endpoint="https://example.openai.azure.com",
        azure_openai_api_key="openai-key-for-tests",
        azure_openai_embedding_deployment="sop-embeddings",
        azure_openai_embedding_dimensions=1536,
        azure_storage_connection_string=(
            "DefaultEndpointsProtocol=https;AccountName=test;"
            "AccountKey=storage-key-for-tests;EndpointSuffix=core.windows.net"
        ),
    )


def test_blob_data_source_uses_configured_private_container_connection() -> None:
    data_source = provisioning.build_blob_data_source(_configured_settings())

    assert isinstance(data_source, SearchIndexerDataSourceConnection)
    payload = data_source.as_dict()
    assert payload["type"] == "azureblob"
    assert payload["container"] == {"name": "sop-source"}
    assert payload["credentials"]["connectionString"].startswith(
        "DefaultEndpointsProtocol=https;"
    )


def test_index_definition_reuses_existing_schema_and_vectorizer() -> None:
    settings = _configured_settings()
    schema = build_search_index_schema(settings)
    fields = {field["name"]: field for field in schema["fields"]}

    assert schema["name"] == settings.azure_ai_search_index_name
    assert len(fields) == 16
    assert fields["chunk_id"]["key"] is True
    assert fields["content_vector"]["dimensions"] == 1536
    assert fields["content_vector"]["vectorSearchProfile"] == "sop-vector-profile"
    assert schema["vectorSearch"]["algorithms"][0]["kind"] == "hnsw"
    assert (
        schema["vectorSearch"]["algorithms"][0]["hnswParameters"]["metric"]
        == "cosine"
    )
    vectorizer = schema["vectorSearch"]["vectorizers"][0]
    assert vectorizer["kind"] == "azureOpenAI"
    assert vectorizer["azureOpenAIParameters"]["apiKey"] == (
        "openai-key-for-tests"
    )
    json.dumps(schema)


def test_embedding_skill_targets_each_json_array_objects_text() -> None:
    skillset = provisioning.build_embedding_skillset(_configured_settings())

    payload = skillset.as_dict()
    skill = payload["skills"][0]
    assert skill["modelName"] == "text-embedding-3-small"
    assert skill["dimensions"] == 1536
    assert skill["context"] == "/document"
    assert skill["inputs"] == [{"name": "text", "source": "/document/text"}]
    assert skill["outputs"] == [
        {"name": "embedding", "targetName": "embedding"}
    ]


def test_indexer_uses_json_array_and_maps_all_chunk_fields_and_vector() -> None:
    indexer = provisioning.build_blob_indexer(_configured_settings())
    schema = build_search_index_schema(_configured_settings())

    payload = indexer.as_dict()
    assert payload["parameters"]["configuration"]["parsingMode"] == "jsonArray"
    assert (
        payload["parameters"]["configuration"]["indexedFileNameExtensions"]
        == ".json"
    )
    assert payload["targetIndexName"] == "maintenance-sop-chunks"
    expected_mappings = [
        ("/chunk_id", "chunk_id"),
        ("/document_id", "document_id"),
        ("/document_title", "title"),
        ("/document_type", "document_type"),
        ("/equipment_type", "equipment_type"),
        ("/section_title", "section"),
        ("/chunk_index", "chunk_index"),
        ("/text", "content"),
        ("/fault_codes", "fault_codes"),
        ("/keywords", "keywords"),
        ("/revision", "revision"),
        ("/status", "status"),
        ("/language", "language"),
        ("/synthetic", "synthetic"),
        ("/source_path", "source_path"),
    ]
    assert provisioning.INDEXER_FIELD_MAPPINGS == tuple(expected_mappings)
    assert payload["fieldMappings"] == [
        {"sourceFieldName": source, "targetFieldName": target}
        for source, target in expected_mappings
    ]
    assert len(payload["fieldMappings"]) == 15
    schema_fields = {field["name"]: field for field in schema["fields"]}
    mapped_targets = {
        mapping["targetFieldName"] for mapping in payload["fieldMappings"]
    }
    assert mapped_targets <= schema_fields.keys()
    assert schema_fields["chunk_id"]["key"] is True
    assert payload["disabled"] is True
    assert not any(
        mapping["sourceFieldName"] == "/overlap_word_count"
        for mapping in payload["fieldMappings"]
    )
    assert payload["outputFieldMappings"] == [
        {
            "sourceFieldName": "/document/embedding/*",
            "targetFieldName": "content_vector",
        }
    ]


def test_checked_in_chunk_array_has_90_fully_mapped_records() -> None:
    chunks_path = (
        Path(__file__).resolve().parents[2]
        / "data"
        / "processed"
        / "sop_chunks.json"
    )
    chunks = json.loads(chunks_path.read_text(encoding="utf-8"))
    mapped_source_fields = {
        source.removeprefix("/")
        for source, _ in provisioning.INDEXER_FIELD_MAPPINGS
    }

    assert len(chunks) == 90
    for chunk in chunks:
        assert set(chunk) == mapped_source_fields | {"overlap_word_count"}
        assert isinstance(chunk["chunk_id"], str)
        assert isinstance(chunk["chunk_index"], int)
        assert isinstance(chunk["text"], str)
        assert isinstance(chunk["fault_codes"], list)
        assert isinstance(chunk["keywords"], list)
        assert isinstance(chunk["synthetic"], bool)


def test_dry_run_does_not_construct_azure_clients(monkeypatch, capsys) -> None:
    environment = {
        "AZURE_AI_SEARCH_ENDPOINT": "https://example.search.windows.net",
        "AZURE_AI_SEARCH_INDEX_NAME": "maintenance-sop-chunks",
        "AZURE_AI_SEARCH_API_KEY": "search-admin-key-for-tests",
        "AZURE_OPENAI_ENDPOINT": "https://example.openai.azure.com",
        "AZURE_OPENAI_API_KEY": "openai-key-for-tests",
        "AZURE_OPENAI_EMBEDDING_DEPLOYMENT": "sop-embeddings",
        "AZURE_OPENAI_EMBEDDING_DIMENSIONS": "1536",
        "AZURE_STORAGE_CONNECTION_STRING": (
            "DefaultEndpointsProtocol=https;AccountName=test;"
            "AccountKey=storage-key-for-tests;EndpointSuffix=core.windows.net"
        ),
    }
    for name, value in environment.items():
        monkeypatch.setenv(name, value)

    with (
        patch.object(
            provisioning,
            "SearchIndexClient",
            side_effect=AssertionError("dry-run must not create Azure clients"),
        ) as index_client,
        patch.object(
            provisioning,
            "SearchIndexerClient",
            side_effect=AssertionError("dry-run must not create Azure clients"),
        ) as indexer_client,
    ):
        assert provisioning.main(["--dry-run"]) == 0

    output = capsys.readouterr().out
    assert "no Azure clients or API calls used" in output
    assert "maintenance-sop-chunks" in output
    assert "sop-source-blob-datasource" in output
    assert "sop-embedding-skillset" in output
    assert "sop-chunks-blob-indexer" in output
    assert "search-admin-key-for-tests" not in output
    assert "openai-key-for-tests" not in output
    assert "storage-key-for-tests" not in output
    index_client.assert_not_called()
    indexer_client.assert_not_called()
