"""Mapping from parsed SOP chunks to Azure AI Search index documents."""

from collections.abc import Sequence
from typing import TypedDict

from industrial_maintenance.knowledge.models import DocumentChunk


class SearchIndexDocument(TypedDict):
    """Fields written to the prepared Azure AI Search index."""

    chunk_id: str
    document_id: str
    title: str
    document_type: str
    equipment_type: str
    section: str
    chunk_index: int
    content: str
    fault_codes: list[str]
    keywords: list[str]
    revision: str
    status: str
    language: str
    synthetic: bool
    source_path: str


def map_chunk_to_search_document(chunk: DocumentChunk) -> SearchIndexDocument:
    """Map source content and metadata without creating a vector.

    The overlap count describes chunk construction, not SOP source metadata, so it
    is not copied into the search index.
    """
    if not isinstance(chunk, DocumentChunk):
        raise TypeError("chunk must be a DocumentChunk instance")

    required_text_fields = {
        "chunk_id": chunk.chunk_id,
        "document_id": chunk.document_id,
        "document_title": chunk.document_title,
        "document_type": chunk.document_type,
        "equipment_type": chunk.equipment_type,
        "section_title": chunk.section_title,
        "text": chunk.text,
        "revision": chunk.revision,
        "status": chunk.status,
        "language": chunk.language,
        "source_path": chunk.source_path,
    }
    empty_fields = [
        name for name, value in required_text_fields.items() if not value.strip()
    ]
    if empty_fields:
        raise ValueError(
            "Chunk contains empty required fields: " + ", ".join(empty_fields)
        )
    if not isinstance(chunk.synthetic, bool):
        raise ValueError("Chunk synthetic metadata must be a boolean")
    if (
        isinstance(chunk.chunk_index, bool)
        or not isinstance(chunk.chunk_index, int)
        or chunk.chunk_index < 1
    ):
        raise ValueError("Chunk index must be a positive integer")
    for field_name, values in (
        ("fault_codes", chunk.fault_codes),
        ("keywords", chunk.keywords),
    ):
        if not isinstance(values, list) or any(
            not isinstance(value, str) or not value.strip() for value in values
        ):
            raise ValueError(f"Chunk {field_name} must contain non-empty strings")

    return {
        "chunk_id": chunk.chunk_id,
        "document_id": chunk.document_id,
        "title": chunk.document_title,
        "document_type": chunk.document_type,
        "equipment_type": chunk.equipment_type,
        "section": chunk.section_title,
        "chunk_index": chunk.chunk_index,
        "content": chunk.text,
        "fault_codes": list(chunk.fault_codes),
        "keywords": list(chunk.keywords),
        "revision": chunk.revision,
        "status": chunk.status,
        "language": chunk.language,
        "synthetic": chunk.synthetic,
        "source_path": chunk.source_path,
    }


def map_chunks_to_search_documents(
    chunks: Sequence[DocumentChunk],
) -> list[SearchIndexDocument]:
    """Map a chunk collection, rejecting duplicate deterministic identifiers."""
    mapped_documents: list[SearchIndexDocument] = []
    seen_chunk_ids: set[str] = set()
    for chunk in chunks:
        document = map_chunk_to_search_document(chunk)
        if document["chunk_id"] in seen_chunk_ids:
            raise ValueError(f"Duplicate chunk_id: {document['chunk_id']}")
        seen_chunk_ids.add(document["chunk_id"])
        mapped_documents.append(document)
    return mapped_documents
