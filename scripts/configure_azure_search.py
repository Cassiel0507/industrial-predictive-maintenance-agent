"""Create or update the Azure AI Search SOP indexing resources."""

import argparse
from collections.abc import Sequence

from azure.core.credentials import AzureKeyCredential
from azure.search.documents.indexes import SearchIndexClient, SearchIndexerClient
from azure.search.documents.indexes.models import (
    AzureOpenAIEmbeddingSkill,
    FieldMapping,
    IndexingParameters,
    IndexingParametersConfiguration,
    InputFieldMappingEntry,
    OutputFieldMappingEntry,
    SearchIndexer,
    SearchIndexerDataContainer,
    SearchIndexerDataSourceConnection,
    SearchIndexerSkillset,
)

from industrial_maintenance.config import AzureSearchSettings
from industrial_maintenance.knowledge.search_schema import (
    build_search_index_schema,
)

DATA_SOURCE_NAME = "sop-source-blob-datasource"
SKILLSET_NAME = "sop-embedding-skillset"
INDEXER_NAME = "sop-chunks-blob-indexer"
BLOB_CONTAINER_NAME = "sop-source"
EMBEDDING_SKILL_NAME = "sop-chunk-embedding"
EXPECTED_DIMENSIONS = 1536

INDEXER_FIELD_MAPPINGS: tuple[tuple[str, str], ...] = (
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
)


def _require_provisioning_settings(settings: AzureSearchSettings) -> None:
    """Reject incomplete cloud settings without opening any Azure clients."""
    required_settings = {
        "AZURE_AI_SEARCH_ENDPOINT": settings.azure_ai_search_endpoint,
        "AZURE_AI_SEARCH_INDEX_NAME": settings.azure_ai_search_index_name,
        "AZURE_AI_SEARCH_API_KEY": settings.azure_ai_search_api_key,
        "AZURE_OPENAI_ENDPOINT": settings.azure_openai_endpoint,
        "AZURE_OPENAI_API_KEY": settings.azure_openai_api_key,
        "AZURE_OPENAI_EMBEDDING_DEPLOYMENT": (
            settings.azure_openai_embedding_deployment
        ),
        "AZURE_STORAGE_CONNECTION_STRING": (
            settings.azure_storage_connection_string
        ),
    }
    missing_settings = [
        name for name, value in required_settings.items() if value is None
    ]
    if missing_settings:
        raise ValueError(
            "Configure the following environment variables: "
            + ", ".join(missing_settings)
            + "."
        )
    if settings.azure_openai_embedding_dimensions != EXPECTED_DIMENSIONS:
        raise ValueError(
            "Azure AI Search provisioning requires "
            f"{EXPECTED_DIMENSIONS} embedding dimensions."
        )


def build_blob_data_source(
    settings: AzureSearchSettings,
) -> SearchIndexerDataSourceConnection:
    """Build the private Blob Storage data source from environment settings."""
    if settings.azure_storage_connection_string is None:
        raise ValueError("Configure AZURE_STORAGE_CONNECTION_STRING.")
    return SearchIndexerDataSourceConnection(
        name=DATA_SOURCE_NAME,
        type="azureblob",
        connection_string=(
            settings.azure_storage_connection_string.get_secret_value()
        ),
        container=SearchIndexerDataContainer(name=BLOB_CONTAINER_NAME),
    )


def build_embedding_skillset(
    settings: AzureSearchSettings,
) -> SearchIndexerSkillset:
    """Build the indexing-time Azure OpenAI embedding skill."""
    if (
        settings.azure_openai_endpoint is None
        or settings.azure_openai_embedding_deployment is None
        or settings.azure_openai_api_key is None
    ):
        raise ValueError(
            "Configure Azure OpenAI endpoint, API key, and embedding deployment."
        )
    if settings.azure_openai_embedding_dimensions != EXPECTED_DIMENSIONS:
        raise ValueError(
            "Azure AI Search provisioning requires "
            f"{EXPECTED_DIMENSIONS} embedding dimensions."
        )

    skill = AzureOpenAIEmbeddingSkill(
        name=EMBEDDING_SKILL_NAME,
        context="/document",
        resource_url=settings.azure_openai_endpoint.rstrip("/"),
        deployment_name=settings.azure_openai_embedding_deployment,
        model_name=settings.azure_openai_embedding_model,
        dimensions=EXPECTED_DIMENSIONS,
        api_key=settings.azure_openai_api_key.get_secret_value(),
        inputs=[
            InputFieldMappingEntry(name="text", source="/document/text"),
        ],
        outputs=[
            OutputFieldMappingEntry(name="embedding", target_name="embedding"),
        ],
    )
    return SearchIndexerSkillset(name=SKILLSET_NAME, skills=[skill])


def build_blob_indexer(settings: AzureSearchSettings) -> SearchIndexer:
    """Build the JSON-array indexer and its source/skill output mappings."""
    if settings.azure_ai_search_index_name is None:
        raise ValueError("Configure AZURE_AI_SEARCH_INDEX_NAME.")
    return SearchIndexer(
        name=INDEXER_NAME,
        data_source_name=DATA_SOURCE_NAME,
        target_index_name=settings.azure_ai_search_index_name,
        skillset_name=SKILLSET_NAME,
        is_disabled=True,
        parameters=IndexingParameters(
            configuration=IndexingParametersConfiguration(
                parsing_mode="jsonArray",
                # Blob indexers filter by extension, so this container should
                # contain only the intended SOP JSON blob.
                indexed_file_name_extensions=".json",
            )
        ),
        field_mappings=[
            FieldMapping(source_field_name=source, target_field_name=target)
            for source, target in INDEXER_FIELD_MAPPINGS
        ],
        output_field_mappings=[
            FieldMapping(
                source_field_name="/document/embedding/*",
                target_field_name="content_vector",
            )
        ],
    )


def configure_azure_search_resources(settings: AzureSearchSettings) -> None:
    """Create or update the index, Blob data source, skillset, and indexer."""
    _require_provisioning_settings(settings)
    if (
        settings.azure_ai_search_endpoint is None
        or settings.azure_ai_search_api_key is None
    ):
        raise ValueError("Configure Azure AI Search endpoint and admin API key.")

    credential = AzureKeyCredential(
        settings.azure_ai_search_api_key.get_secret_value()
    )
    index_client = SearchIndexClient(
        endpoint=settings.azure_ai_search_endpoint,
        credential=credential,
    )
    indexer_client = SearchIndexerClient(
        endpoint=settings.azure_ai_search_endpoint,
        credential=credential,
    )

    index_client.create_or_update_index(build_search_index_schema(settings))
    indexer_client.create_or_update_data_source_connection(
        build_blob_data_source(settings)
    )
    indexer_client.create_or_update_skillset(build_embedding_skillset(settings))
    indexer_client.create_or_update_indexer(build_blob_indexer(settings))


def main(argv: Sequence[str] | None = None) -> int:
    """Validate settings, optionally print the plan, or configure Azure resources."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="validate configuration and print resource names without Azure calls",
    )
    args = parser.parse_args(argv)

    settings = AzureSearchSettings.from_environment()
    _require_provisioning_settings(settings)

    if args.dry_run:
        print("Dry run: configuration valid; no Azure clients or API calls used.")
        print(f"Data source: {DATA_SOURCE_NAME}")
        print(f"Index: {settings.azure_ai_search_index_name}")
        print(f"Skillset: {SKILLSET_NAME}")
        print(f"Indexer: {INDEXER_NAME}")
        return 0

    configure_azure_search_resources(settings)
    print("Azure AI Search SOP resources created or updated.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
