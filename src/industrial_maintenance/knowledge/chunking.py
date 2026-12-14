"""Deterministic section-aware semantic chunking for parsed SOP documents."""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import TypeAdapter

from industrial_maintenance.knowledge.models import DocumentChunk, ParsedDocument

DEFAULT_TARGET_WORDS = 300
DEFAULT_OVERLAP_WORDS = 50
_PREAMBLE_TITLE = "Preamble"
_WORD_PATTERN = re.compile(r"\b[\w]+(?:[-’'][\w]+)*\b", flags=re.UNICODE)
_NON_WHITESPACE_PATTERN = re.compile(r"\S+")
_SENTENCE_END_PATTERN = re.compile(r"[.!?]+[\"'’”)\]]*(?=\s+)")
_ABBREVIATIONS = (
    "e.g.",
    "i.e.",
    "etc.",
    "vs.",
    "mr.",
    "mrs.",
    "ms.",
    "dr.",
    "prof.",
    "no.",
    "fig.",
    "approx.",
    "cf.",
)

_CHUNK_LIST_ADAPTER = TypeAdapter(list[DocumentChunk])


class ChunkingError(ValueError):
    """Report invalid chunking settings or structurally unusable section text."""


def count_words(text: str) -> int:
    """Count Unicode words consistently for chunk sizing and reports."""
    return len(_WORD_PATTERN.findall(text))


def chunk_documents(
    documents: Sequence[ParsedDocument],
    *,
    target_words: int = DEFAULT_TARGET_WORDS,
    overlap_words: int = DEFAULT_OVERLAP_WORDS,
) -> list[DocumentChunk]:
    """Chunk each preamble and section without crossing document or section edges."""
    if target_words < 1:
        raise ChunkingError("target_words must be a positive integer.")
    if overlap_words < 0 or overlap_words >= target_words:
        raise ChunkingError(
            "overlap_words must be non-negative and smaller than target_words."
        )
    document_ids = [document.metadata.document_id for document in documents]
    if len(document_ids) != len(set(document_ids)):
        raise ChunkingError("Parsed documents must have unique document IDs.")

    chunks: list[DocumentChunk] = []
    ordered_documents = sorted(
        documents,
        key=lambda document: (
            document.metadata.document_id,
            document.source_path.casefold(),
        ),
    )
    for document in ordered_documents:
        document_chunk_index = 0
        source_sections = []
        if document.preamble.strip():
            source_sections.append((_PREAMBLE_TITLE, document.preamble))
        source_sections.extend(
            (section.title, section.text) for section in document.sections
        )
        for section_title, section_text in source_sections:
            section_chunks = _chunk_section(
                section_text,
                target_words=target_words,
                overlap_words=overlap_words,
            )
            for text, reused_word_count in section_chunks:
                metadata = document.metadata
                document_chunk_index += 1
                chunks.append(
                    DocumentChunk(
                        chunk_id=(
                            f"{metadata.document_id}-C{document_chunk_index:04d}"
                        ),
                        document_id=metadata.document_id,
                        document_title=metadata.title,
                        document_type=metadata.document_type,
                        equipment_type=metadata.equipment_type,
                        section_title=section_title,
                        chunk_index=document_chunk_index,
                        text=text,
                        fault_codes=list(metadata.fault_codes),
                        keywords=list(metadata.keywords),
                        revision=metadata.revision,
                        status=metadata.status,
                        language=metadata.language,
                        synthetic=metadata.synthetic,
                        source_path=document.source_path,
                        overlap_word_count=reused_word_count,
                    )
                )
    return chunks


def serialize_chunks_json(
    chunks: Sequence[DocumentChunk], *, indent: int = 2
) -> str:
    """Serialize chunks as portable UTF-8-compatible JSON text."""
    return json.dumps(
        [chunk.model_dump(mode="json") for chunk in chunks],
        ensure_ascii=False,
        indent=indent,
    )


def deserialize_chunks_json(payload: str) -> list[DocumentChunk]:
    """Validate JSON text and restore its structured chunk representation."""
    return _CHUNK_LIST_ADAPTER.validate_json(payload)


def _chunk_section(
    text: str, *, target_words: int, overlap_words: int
) -> list[tuple[str, int]]:
    units = _section_units(text, target_words)
    if not units:
        raise ChunkingError("Cannot create chunks from an empty section.")

    base_groups: list[list[_TextUnit]] = []
    current_group: list[_TextUnit] = []
    current_word_count = 0
    for unit in units:
        unit_word_count = count_words(unit.text)
        if current_group and current_word_count + unit_word_count > target_words:
            base_groups.append(current_group)
            current_group = []
            current_word_count = 0
        current_group.append(unit)
        current_word_count += unit_word_count
    if current_group:
        base_groups.append(current_group)

    if len(base_groups) > 1:
        final_word_count = _group_word_count(base_groups[-1])
        combined_word_count = _group_word_count(base_groups[-2]) + final_word_count
        minimum_chunk_words = min(100, max(1, target_words // 2))
        if (
            final_word_count < minimum_chunk_words
            and combined_word_count <= target_words
        ):
            base_groups[-2].extend(base_groups.pop())

    base_texts = [_render_units(group) for group in base_groups]
    section_chunks: list[tuple[str, int]] = []
    for index, base_text in enumerate(base_texts):
        overlap_text = (
            _overlap_suffix(base_texts[index - 1], overlap_words)
            if index > 0 and overlap_words
            else ""
        )
        chunk_text = (
            f"{overlap_text}\n\n{base_text}" if overlap_text else base_text
        ).strip()
        section_chunks.append((chunk_text, count_words(overlap_text)))
    return section_chunks


def _section_units(text: str, target_words: int) -> list["_TextUnit"]:
    units: list[_TextUnit] = []
    paragraphs = [
        paragraph.strip()
        for paragraph in re.split(r"\n[ \t]*\n+", text.strip())
        if paragraph.strip()
    ]
    for paragraph_index, paragraph in enumerate(paragraphs):
        if count_words(paragraph) <= target_words:
            fragments = [paragraph]
        else:
            fragments = _split_long_paragraph(paragraph, target_words)
        units.extend(
            _TextUnit(paragraph_index=paragraph_index, text=fragment)
            for fragment in fragments
            if fragment.strip()
        )
    return units


def _split_long_paragraph(paragraph: str, target_words: int) -> list[str]:
    sentence_fragments = _split_sentences(paragraph)
    if len(sentence_fragments) == 1:
        return _split_at_whitespace(paragraph, target_words)

    fragments: list[str] = []
    for sentence in sentence_fragments:
        if count_words(sentence) > target_words:
            fragments.extend(_split_at_whitespace(sentence, target_words))
        else:
            fragments.append(sentence)
    return fragments


def _split_sentences(paragraph: str) -> list[str]:
    boundaries: list[int] = []
    for match in _SENTENCE_END_PATTERN.finditer(paragraph):
        prefix = paragraph[: match.end()].rstrip().casefold()
        if any(prefix.endswith(abbreviation) for abbreviation in _ABBREVIATIONS):
            continue
        next_character = paragraph[match.end() :].lstrip()[:1]
        if next_character and (
            next_character.isupper()
            or next_character.isdigit()
            or next_character in {'"', "'", "“", "‘", "("}
        ):
            boundaries.append(match.end())

    if not boundaries:
        return [paragraph]
    fragments: list[str] = []
    start = 0
    for boundary in boundaries:
        fragments.append(paragraph[start:boundary])
        start = boundary
    fragments.append(paragraph[start:])
    return fragments


def _split_at_whitespace(text: str, maximum_words: int) -> list[str]:
    tokens = list(_NON_WHITESPACE_PATTERN.finditer(text))
    if len(tokens) <= maximum_words:
        return [text]

    fragments: list[str] = []
    for start_token in range(0, len(tokens), maximum_words):
        end_token = min(start_token + maximum_words, len(tokens))
        start = 0 if start_token == 0 else tokens[start_token].start()
        end = (
            len(text)
            if end_token == len(tokens)
            else tokens[end_token].start()
        )
        fragments.append(text[start:end])
    return fragments


def _render_units(units: Sequence["_TextUnit"]) -> str:
    rendered = ""
    previous_paragraph_index: int | None = None
    for unit in units:
        if previous_paragraph_index is None:
            rendered = unit.text
        elif unit.paragraph_index != previous_paragraph_index:
            rendered += "\n\n" + unit.text
        else:
            rendered += unit.text
        previous_paragraph_index = unit.paragraph_index
    return rendered.strip()


def _group_word_count(units: Sequence["_TextUnit"]) -> int:
    return sum(count_words(unit.text) for unit in units)


def _overlap_suffix(text: str, overlap_words: int) -> str:
    word_matches = list(_WORD_PATTERN.finditer(text))
    if not word_matches:
        return ""
    start_word = max(0, len(word_matches) - overlap_words)
    return text[word_matches[start_word].start() :].strip()


@dataclass(frozen=True)
class _TextUnit:
    """A paragraph or a source-preserving fragment from one long paragraph."""

    paragraph_index: int
    text: str
