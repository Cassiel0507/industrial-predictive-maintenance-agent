"""Offline tests for mapping SOP chunks to index documents."""

import pytest

from industrial_maintenance.knowledge.models import DocumentChunk
from industrial_maintenance.knowledge.search_documents import (
    map_chunk_to_search_document,
    map_chunks_to_search_documents,
)


def _chunk(chunk_id: str = "SOP-001-C0001") -> DocumentChunk:
    return DocumentChunk(
        chunk_id=chunk_id,
        document_id="SOP-001",
        document_title="Synthetic spindle procedure",
        document_type="troubleshooting",
        equipment_type="CNC milling machine",
        section_title="Troubleshooting Procedure",
        chunk_index=1,
        text="Inspect the spindle lubrication system.",
        fault_codes=["ERR-001"],
        keywords=["spindle", "lubrication"],
        revision="1.0",
        status="active",
        language="en",
        synthetic=True,
        source_path="documents/sop/SOP-001.md",
        overlap_word_count=0,
    )


def test_mapping_preserves_chunk_content_and_source_metadata() -> None:
    chunk = _chunk()

    document = map_chunk_to_search_document(chunk)

    assert document == {
        "chunk_id": chunk.chunk_id,
        "document_id": chunk.document_id,
        "title": chunk.document_title,
        "document_type": chunk.document_type,
        "equipment_type": chunk.equipment_type,
        "section": chunk.section_title,
        "chunk_index": chunk.chunk_index,
        "content": chunk.text,
        "fault_codes": chunk.fault_codes,
        "keywords": chunk.keywords,
        "revision": chunk.revision,
        "status": chunk.status,
        "language": chunk.language,
        "synthetic": chunk.synthetic,
        "source_path": chunk.source_path,
    }
    assert "content_vector" not in document
    assert "overlap_word_count" not in document


def test_mapping_rejects_empty_required_metadata_and_duplicate_chunk_ids() -> None:
    invalid_chunk = _chunk().model_copy(update={"document_title": " "})
    with pytest.raises(ValueError, match="document_title"):
        map_chunk_to_search_document(invalid_chunk)

    with pytest.raises(ValueError, match="Duplicate chunk_id"):
        map_chunks_to_search_documents([_chunk(), _chunk()])


def test_mapping_returns_an_empty_collection_for_no_chunks() -> None:
    assert map_chunks_to_search_documents([]) == []
