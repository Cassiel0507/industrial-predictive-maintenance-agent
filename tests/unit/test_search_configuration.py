"""Offline tests for optional Azure hybrid-search configuration."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from industrial_maintenance import config
from industrial_maintenance.config import AzureSearchSettings


def test_azure_search_settings_are_optional_for_local_use() -> None:
    settings = AzureSearchSettings.from_environment({})

    assert settings.azure_ai_search_endpoint is None
    assert settings.azure_ai_search_index_name is None
    assert settings.azure_openai_endpoint is None
    assert settings.azure_openai_embedding_model == "text-embedding-3-small"
    assert settings.azure_openai_embedding_deployment is None
    assert settings.azure_openai_embedding_dimensions == 1536


def test_azure_search_settings_load_project_env_independent_of_cwd(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_root = tmp_path / "project"
    project_root.mkdir()
    (project_root / ".env").write_text(
        "\n".join(
            [
                "AZURE_AI_SEARCH_ENDPOINT=https://example.search.windows.net",
                "AZURE_AI_SEARCH_INDEX_NAME=dotenv-index",
                "AZURE_AI_SEARCH_API_KEY=dotenv-search-key",
                "AZURE_OPENAI_ENDPOINT=https://example.openai.azure.com",
                "AZURE_OPENAI_API_KEY=dotenv-openai-key",
                "AZURE_OPENAI_EMBEDDING_DEPLOYMENT=dotenv-embedding",
                "AZURE_STORAGE_CONNECTION_STRING=dotenv-storage-connection",
            ]
        ),
        encoding="utf-8",
    )
    working_directory = tmp_path / "other-directory"
    working_directory.mkdir()
    monkeypatch.chdir(working_directory)
    monkeypatch.setattr(config, "_PROJECT_ROOT", project_root)

    environment_names = (
        "AZURE_AI_SEARCH_ENDPOINT",
        "AZURE_AI_SEARCH_INDEX_NAME",
        "AZURE_AI_SEARCH_API_KEY",
        "AZURE_OPENAI_ENDPOINT",
        "AZURE_OPENAI_API_KEY",
        "AZURE_OPENAI_EMBEDDING_DEPLOYMENT",
        "AZURE_STORAGE_CONNECTION_STRING",
    )
    for name in environment_names:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("AZURE_AI_SEARCH_INDEX_NAME", "process-index")

    settings = AzureSearchSettings.from_environment()

    assert settings.azure_ai_search_endpoint == "https://example.search.windows.net"
    assert settings.azure_ai_search_index_name == "process-index"
    assert settings.azure_ai_search_api_key is not None
    assert settings.azure_openai_endpoint == "https://example.openai.azure.com"
    assert settings.azure_openai_api_key is not None
    assert settings.azure_openai_embedding_deployment == "dotenv-embedding"
    assert settings.azure_storage_connection_string is not None


def test_azure_search_settings_read_environment_without_credentials() -> None:
    settings = AzureSearchSettings.from_environment(
        {
            "AZURE_AI_SEARCH_ENDPOINT": "https://example.search.windows.net/",
            "AZURE_AI_SEARCH_INDEX_NAME": "maintenance-sop-chunks",
            "AZURE_OPENAI_ENDPOINT": "https://example.openai.azure.com",
            "AZURE_OPENAI_EMBEDDING_MODEL": "text-embedding-3-small",
            "AZURE_OPENAI_EMBEDDING_DEPLOYMENT": "sop-embeddings",
            "AZURE_OPENAI_EMBEDDING_DIMENSIONS": "1536",
        }
    )

    assert settings.azure_ai_search_index_name == "maintenance-sop-chunks"
    assert settings.azure_openai_embedding_deployment == "sop-embeddings"
    assert settings.azure_openai_embedding_dimensions == 1536
    with pytest.raises(ValidationError):
        settings.azure_ai_search_index_name = "changed"


@pytest.mark.parametrize(
    "endpoint",
    ["http://example.search.windows.net", "https://user:password@example.com"],
)
def test_azure_search_settings_reject_insecure_or_credential_urls(
    endpoint: str,
) -> None:
    with pytest.raises(ValidationError):
        AzureSearchSettings(azure_ai_search_endpoint=endpoint)


def test_azure_search_settings_reject_unsupported_embedding_configuration() -> None:
    with pytest.raises(ValidationError):
        AzureSearchSettings(azure_openai_embedding_model="another-model")
    with pytest.raises(ValidationError):
        AzureSearchSettings(azure_openai_embedding_dimensions=1537)
