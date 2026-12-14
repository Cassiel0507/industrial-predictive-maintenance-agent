"""Azure AI Search implementation of the SOP hybrid-search contract."""

from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.search.documents.models import VectorizableTextQuery

from industrial_maintenance.config import AzureSearchSettings
from industrial_maintenance.knowledge.retrieval import (
    HybridSearchResult,
    MetadataFilters,
    build_odata_filter,
)

_RESULT_FIELDS = [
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


class AzureSearchBackend:
    """Run one keyword-plus-vector query against a configured SOP index."""

    def __init__(self, settings: AzureSearchSettings) -> None:
        if not isinstance(settings, AzureSearchSettings):
            raise TypeError("settings must be an AzureSearchSettings instance")

        required_settings = {
            "AZURE_AI_SEARCH_ENDPOINT": settings.azure_ai_search_endpoint,
            "AZURE_AI_SEARCH_INDEX_NAME": settings.azure_ai_search_index_name,
            "AZURE_AI_SEARCH_API_KEY": settings.azure_ai_search_api_key,
        }
        missing_settings = [
            name for name, value in required_settings.items() if value is None
        ]
        if missing_settings:
            raise ValueError(
                "Configure the following Azure AI Search settings: "
                + ", ".join(missing_settings)
                + "."
            )

        self._client = SearchClient(
            endpoint=settings.azure_ai_search_endpoint,
            index_name=settings.azure_ai_search_index_name,
            credential=AzureKeyCredential(
                settings.azure_ai_search_api_key.get_secret_value()
            ),
        )

    def hybrid_search(
        self,
        query: str,
        *,
        top_k: int = 5,
        filters: MetadataFilters | None = None,
    ) -> list[HybridSearchResult]:
        """Return Azure's ordered results for one RRF hybrid search."""
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be a non-empty string")
        if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k < 1:
            raise ValueError("top_k must be a positive integer")
        if filters is not None and not isinstance(filters, MetadataFilters):
            raise TypeError("filters must be a MetadataFilters instance")

        vector_query = VectorizableTextQuery(
            text=query,
            k_nearest_neighbors=top_k,
            fields="content_vector",
        )
        search_results = self._client.search(
            search_text=query,
            vector_queries=[vector_query],
            top=top_k,
            filter=build_odata_filter(filters),
            select=_RESULT_FIELDS,
        )

        return [
            HybridSearchResult(
                chunk_id=result["chunk_id"],
                document_id=result["document_id"],
                title=result["title"],
                section=result["section"],
                content=result["content"],
                score=result["@search.score"],
                equipment_type=result.get("equipment_type"),
                document_type=result.get("document_type"),
                status=result.get("status"),
                language=result.get("language"),
                fault_codes=result.get("fault_codes"),
                synthetic=result.get("synthetic"),
            )
            for result in search_results
        ]
