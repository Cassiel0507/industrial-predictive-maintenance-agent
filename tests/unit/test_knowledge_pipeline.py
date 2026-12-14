"""Offline integration test for loading, parsing, chunking, and JSON round trips."""

from pathlib import Path

from industrial_maintenance.knowledge.chunking import (
    chunk_documents,
    deserialize_chunks_json,
    serialize_chunks_json,
)
from industrial_maintenance.knowledge.document_loader import load_markdown_documents
from industrial_maintenance.knowledge.document_parser import parse_documents
from industrial_maintenance.knowledge.search_documents import (
    map_chunks_to_search_documents,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SOP_DIRECTORY = PROJECT_ROOT / "documents" / "sop"


def test_complete_sop_pipeline_preserves_metadata_and_json_traceability() -> None:
    loaded_documents = load_markdown_documents(SOP_DIRECTORY)
    parsed_documents = parse_documents(loaded_documents)
    chunks = chunk_documents(parsed_documents)

    assert len(loaded_documents) == 10
    assert len(parsed_documents) == 10
    assert chunks
    assert {chunk.document_id for chunk in chunks} == {
        document.metadata.document_id for document in parsed_documents
    }
    assert len({chunk.chunk_id for chunk in chunks}) == len(chunks)
    assert all(chunk.text.strip() for chunk in chunks)
    assert all(chunk.synthetic is True for chunk in chunks)
    assert all(chunk.fault_codes and chunk.keywords for chunk in chunks)
    assert all(chunk.source_path.endswith(".md") for chunk in chunks)

    payload = serialize_chunks_json(chunks)
    restored_chunks = deserialize_chunks_json(payload)
    search_documents = map_chunks_to_search_documents(restored_chunks)

    assert restored_chunks == chunks
    assert len(search_documents) == len(chunks)
    assert search_documents[0]["content"] == chunks[0].text
    assert search_documents[0]["title"] == chunks[0].document_title
    assert search_documents[0]["section"] == chunks[0].section_title
    assert search_documents[0]["source_path"] == chunks[0].source_path
    assert all("content_vector" not in document for document in search_documents)
    assert "SOP-" in payload
    assert "Spindle Overheating" in payload
