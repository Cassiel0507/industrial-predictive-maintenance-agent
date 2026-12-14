"""Offline tests for deterministic, section-aware SOP semantic chunking."""

import re
from collections.abc import Sequence

import pytest

from industrial_maintenance.knowledge.chunking import (
    ChunkingError,
    chunk_documents,
    count_words,
)
from industrial_maintenance.knowledge.models import (
    DocumentChunk,
    DocumentMetadata,
    DocumentSection,
    ParsedDocument,
)

_WORD_PATTERN = re.compile(r"\b[\w]+(?:[-’'][\w]+)*\b", flags=re.UNICODE)


def _parsed_document(
    sections: list[DocumentSection],
    *,
    document_id: str = "SOP-TEST",
    preamble: str = "",
) -> ParsedDocument:
    return ParsedDocument(
        metadata=DocumentMetadata(
            document_id=document_id,
            title=f"Title for {document_id}",
            document_type="troubleshooting_sop",
            equipment_type="generic test equipment",
            revision="1.0",
            status="synthetic_demonstration",
            language="en",
            synthetic=True,
            fault_codes=["ERR-TEST"],
            keywords=["test"],
        ),
        source_path=f"{document_id}.md",
        preamble=preamble,
        sections=sections,
    )


def _words(text: str) -> list[str]:
    return _WORD_PATTERN.findall(text)


def _assert_reconstructed_words(
    chunks: Sequence[DocumentChunk], source_text: str
) -> None:
    reconstructed: list[str] = []
    previous_chunk_words: list[str] = []
    for chunk in chunks:
        chunk_words = _words(chunk.text)
        overlap_count = chunk.overlap_word_count
        if overlap_count:
            assert previous_chunk_words[-overlap_count:] == chunk_words[:overlap_count]
        reconstructed.extend(chunk_words[overlap_count:])
        previous_chunk_words = chunk_words
    assert reconstructed == _words(source_text)


def test_short_section_stays_intact_and_keeps_source_association() -> None:
    source_text = (
        "\nA concise first paragraph.\n\n"
        "A second paragraph stays in the same section.\n"
    )
    document = _parsed_document(
        [DocumentSection(title="2. Symptoms and Detection", text=source_text)]
    )

    (chunk,) = chunk_documents([document])

    assert chunk.section_title == "2. Symptoms and Detection"
    assert chunk.document_id == "SOP-TEST"
    assert chunk.document_title == "Title for SOP-TEST"
    assert chunk.source_path == "SOP-TEST.md"
    assert chunk.text == (
        "A concise first paragraph.\n\n"
        "A second paragraph stays in the same section."
    )
    assert chunk.overlap_word_count == 0
    _assert_reconstructed_words([chunk], source_text)


def test_short_adjacent_paragraphs_are_grouped_without_small_chunks() -> None:
    source_text = (
        "One paragraph contains several useful words for context.\n\n"
        "A second paragraph can remain beside it in this same section."
    )
    document = _parsed_document([DocumentSection(title="1. Scope", text=source_text)])

    (chunk,) = chunk_documents(
        [document], target_words=30, overlap_words=5
    )

    assert count_words(chunk.text) == count_words(source_text)
    assert "\n\n" in chunk.text
    _assert_reconstructed_words([chunk], source_text)


def test_long_paragraph_splits_at_sentence_boundaries_and_overlaps() -> None:
    source_text = " ".join(
        f"Sentence {index:03d} records a distinct machine observation for review."
        for index in range(32)
    )
    document = _parsed_document(
        [DocumentSection(title="4. Troubleshooting Procedure", text=source_text)]
    )

    chunks = chunk_documents([document], target_words=40, overlap_words=8)

    assert len(chunks) > 2
    assert chunks[0].overlap_word_count == 0
    assert all(
        chunk.section_title == "4. Troubleshooting Procedure" for chunk in chunks
    )
    assert all(0 <= chunk.overlap_word_count <= 8 for chunk in chunks)
    assert all(chunk.text.rstrip().endswith(".") for chunk in chunks[:-1])
    assert max(count_words(chunk.text) for chunk in chunks) <= 48
    _assert_reconstructed_words(chunks, source_text)


def test_unusually_long_sentence_uses_safe_whitespace_fallback() -> None:
    source_text = " ".join(f"token{index:03d}" for index in range(73))
    document = _parsed_document(
        [DocumentSection(title="4. Troubleshooting Procedure", text=source_text)]
    )

    chunks = chunk_documents([document], target_words=12, overlap_words=3)

    assert len(chunks) > 5
    assert all(count_words(chunk.text) <= 15 for chunk in chunks)
    _assert_reconstructed_words(chunks, source_text)


def test_overlap_never_crosses_sections_or_documents() -> None:
    repeated_text = " ".join(
        f"Observation {index:03d} is recorded for the same subsystem."
        for index in range(24)
    )
    first_document = _parsed_document(
        [
            DocumentSection(title="Section A", text=repeated_text),
            DocumentSection(title="Section B", text=repeated_text),
        ],
        document_id="SOP-A",
    )
    second_document = _parsed_document(
        [DocumentSection(title="Section A", text=repeated_text)],
        document_id="SOP-B",
    )

    chunks = chunk_documents(
        [second_document, first_document],
        target_words=30,
        overlap_words=6,
    )

    assert [chunk.document_id for chunk in chunks] == sorted(
        chunk.document_id for chunk in chunks
    )
    assert chunks[0].document_id == "SOP-A"
    for index, chunk in enumerate(chunks):
        if index == 0 or (
            chunks[index - 1].document_id != chunk.document_id
            or chunks[index - 1].section_title != chunk.section_title
        ):
            assert chunk.overlap_word_count == 0
    assert len({chunk.chunk_id for chunk in chunks}) == len(chunks)


def test_ids_and_chunk_order_are_deterministic() -> None:
    text = " ".join(f"item{index:03d}" for index in range(95))
    document = _parsed_document([DocumentSection(title="A section", text=text)])

    first_run = chunk_documents([document], target_words=20, overlap_words=4)
    second_run = chunk_documents([document], target_words=20, overlap_words=4)

    assert [chunk.model_dump() for chunk in first_run] == [
        chunk.model_dump() for chunk in second_run
    ]
    assert [chunk.chunk_index for chunk in first_run] == list(
        range(1, len(first_run) + 1)
    )
    assert len({chunk.chunk_id for chunk in first_run}) == len(first_run)


@pytest.mark.parametrize(
    ("target_words", "overlap_words"),
    [(0, 0), (10, -1), (10, 10)],
)
def test_rejects_invalid_chunk_sizes(
    target_words: int, overlap_words: int
) -> None:
    document = _parsed_document(
        [DocumentSection(title="A section", text="Some source text.")]
    )

    with pytest.raises(ChunkingError):
        chunk_documents(
            [document],
            target_words=target_words,
            overlap_words=overlap_words,
        )


def test_rejects_duplicate_document_ids_before_creating_chunks() -> None:
    document = _parsed_document(
        [DocumentSection(title="A section", text="Some source text.")]
    )

    with pytest.raises(ChunkingError, match="unique document IDs"):
        chunk_documents([document, document])
