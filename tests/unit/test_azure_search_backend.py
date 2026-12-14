"""Offline tests for the Azure AI Search hybrid backend."""

from unittest.mock import MagicMock, patch

import pytest
from azure.core.credentials import AzureKeyCredential
from azure.search.documents.models import VectorizableTextQuery
from pydantic import ValidationError

from industrial_maintenance.config import AzureSearchSettings
from industrial_maintenance.knowledge.azure_search_backend import AzureSearchBackend
from industrial_maintenance.knowledge.retrieval import (
    HybridSearchResult,
    MetadataFilters,
)


def _settings(**overrides: object) -> AzureSearchSettings:
    values: dict[str, object] = {
        "azure_ai_search_endpoint": "https://example.search.windows.net",
        "azure_ai_search_index_name": "maintenance-sop-chunks",
        "azure_ai_search_api_key": "test-admin-key",
    }
    values.update(overrides)
    return AzureSearchSettings(**values)


def _search_document(
    chunk_id: str,
    *,
    score: float,
    content: str,
) -> dict[str, object]:
    return {
        "chunk_id": chunk_id,
        "document_id": "SOP-001",
        "title": "Spindle Overheating",
        "section": "Inspection",
        "content": content,
        "equipment_type": "generic industrial machining equipment",
        "document_type": "troubleshooting_sop",
        "status": "synthetic_demonstration",
        "language": "en",
        "fault_codes": ["ERR-101"],
        "synthetic": True,
        "@search.score": score,
    }


def _create_backend(
    settings: AzureSearchSettings | None = None,
) -> tuple[AzureSearchBackend, MagicMock]:
    with patch(
        "industrial_maintenance.knowledge.azure_search_backend.SearchClient"
    ) as search_client:
        backend = AzureSearchBackend(settings or _settings())
    return backend, search_client.return_value


def test_backend_uses_search_endpoint_index_and_admin_key() -> None:
    settings = _settings()

    with patch(
        "industrial_maintenance.knowledge.azure_search_backend.SearchClient"
    ) as search_client:
        AzureSearchBackend(settings)

    args = search_client.call_args.kwargs
    assert args["endpoint"] == "https://example.search.windows.net"
    assert args["index_name"] == "maintenance-sop-chunks"
    assert isinstance(args["credential"], AzureKeyCredential)
    assert args["credential"].key == "test-admin-key"


@pytest.mark.parametrize(
    ("field", "environment_name"),
    [
        ("azure_ai_search_endpoint", "AZURE_AI_SEARCH_ENDPOINT"),
        ("azure_ai_search_index_name", "AZURE_AI_SEARCH_INDEX_NAME"),
        ("azure_ai_search_api_key", "AZURE_AI_SEARCH_API_KEY"),
    ],
)
def test_backend_rejects_missing_required_settings(
    field: str,
    environment_name: str,
) -> None:
    with patch(
        "industrial_maintenance.knowledge.azure_search_backend.SearchClient"
    ) as search_client:
        with pytest.raises(ValueError, match=environment_name):
            AzureSearchBackend(_settings(**{field: None}))

    search_client.assert_not_called()


def test_backend_rejects_invalid_endpoint_configuration() -> None:
    with pytest.raises(ValidationError):
        _settings(azure_ai_search_endpoint="http://example.search.windows.net")


def test_hybrid_search_sends_keyword_vector_filter_and_requested_fields() -> None:
    backend, search_client = _create_backend()
    query = "Machine failure=1; spindle temperature=high"
    filters = MetadataFilters(
        equipment_type="generic industrial machining equipment",
        status="synthetic_demonstration",
        fault_codes=["ERR-101"],
        synthetic=True,
    )
    search_client.search.return_value = []

    results = backend.hybrid_search(query, top_k=3, filters=filters)

    assert results == []
    search_client.search.assert_called_once()
    request = search_client.search.call_args.kwargs
    assert request["search_text"] == query
    assert request["top"] == 3
    assert request["filter"] == (
        "equipment_type eq 'generic industrial machining equipment' and "
        "status eq 'synthetic_demonstration' and "
        "fault_codes/any(code: code eq 'ERR-101') and synthetic eq true"
    )
    assert request["select"] == [
        "chunk_id",
        "document_id",
        "title",
        "section",
        "content",
        "equipment_type",
        "document_type",
        "status",
        "language",
        "fault_codes",
        "synthetic",
    ]

    vector_query = request["vector_queries"][0]
    assert isinstance(vector_query, VectorizableTextQuery)
    assert vector_query.as_dict() == {
        "text": query,
        "k": 3,
        "fields": "content_vector",
        "kind": "text",
    }


def test_hybrid_search_uses_existing_odata_filter_builder() -> None:
    backend, search_client = _create_backend()
    filters = MetadataFilters(language="en")
    search_client.search.return_value = []

    with patch(
        "industrial_maintenance.knowledge.azure_search_backend.build_odata_filter",
        return_value="language eq 'en'",
    ) as build_filter:
        backend.hybrid_search("spindle", filters=filters)

    build_filter.assert_called_once_with(filters)
    assert search_client.search.call_args.kwargs["filter"] == "language eq 'en'"


def test_search_results_preserve_order_content_and_metadata() -> None:
    backend, search_client = _create_backend()
    first_content = "Original SOP passage.\nKeep its line break."
    second_content = "Second original passage."
    search_client.search.return_value = iter(
        [
            _search_document("chunk-2", score=0.82, content=first_content),
            _search_document("chunk-1", score=0.71, content=second_content),
        ]
    )

    results = backend.hybrid_search("spindle")

    assert [result.chunk_id for result in results] == ["chunk-2", "chunk-1"]
    assert [result.content for result in results] == [
        first_content,
        second_content,
    ]
    assert [result.score for result in results] == [0.82, 0.71]
    assert results[0] == HybridSearchResult(
        chunk_id="chunk-2",
        document_id="SOP-001",
        title="Spindle Overheating",
        section="Inspection",
        content=first_content,
        score=0.82,
        equipment_type="generic industrial machining equipment",
        document_type="troubleshooting_sop",
        status="synthetic_demonstration",
        language="en",
        fault_codes=["ERR-101"],
        synthetic=True,
    )


def test_empty_search_results_return_empty_list() -> None:
    backend, search_client = _create_backend()
    search_client.search.return_value = []

    assert backend.hybrid_search("no matching chunks") == []


def test_search_sdk_errors_propagate() -> None:
    backend, search_client = _create_backend()
    error = RuntimeError("Azure Search request failed")
    search_client.search.side_effect = error

    with pytest.raises(RuntimeError) as raised:
        backend.hybrid_search("spindle")

    assert raised.value is error


@pytest.mark.parametrize("top_k", [0, -1, True, 1.5])
def test_backend_rejects_invalid_top_k(top_k: int | float) -> None:
    backend, search_client = _create_backend()

    with pytest.raises(ValueError, match="top_k"):
        backend.hybrid_search("spindle", top_k=top_k)  # type: ignore[arg-type]

    search_client.search.assert_not_called()


def test_backend_rejects_empty_query_and_invalid_filters() -> None:
    backend, search_client = _create_backend()

    with pytest.raises(ValueError, match="query"):
        backend.hybrid_search(" ")
    with pytest.raises(TypeError, match="MetadataFilters"):
        backend.hybrid_search("spindle", filters={"status": "active"})  # type: ignore[arg-type]

    search_client.search.assert_not_called()
