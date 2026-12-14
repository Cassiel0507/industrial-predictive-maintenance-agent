"""Offline tests for SOP metadata validation and section extraction."""

from pathlib import Path

import pytest

from industrial_maintenance.knowledge.document_loader import load_markdown_documents
from industrial_maintenance.knowledge.document_parser import (
    REQUIRED_SECTION_TITLES,
    DocumentValidationError,
    parse_document,
    parse_documents,
)
from industrial_maintenance.knowledge.models import LoadedMarkdownDocument

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SOP_DIRECTORY = PROJECT_ROOT / "documents" / "sop"
VALID_METADATA = {
    "document_id": "SOP-TEST",
    "title": "Test Procedure",
    "document_type": "troubleshooting_sop",
    "equipment_type": "generic test equipment",
    "revision": "1.0",
    "status": "synthetic_demonstration",
    "language": "en",
    "synthetic": True,
    "fault_codes": ["ERR-TEST"],
    "keywords": ["signal", "test"],
}


def _valid_body() -> str:
    sections = [
        f"## {title}\n\nContent for {title}.\n" for title in REQUIRED_SECTION_TITLES
    ]
    return (
        "# SOP-TEST — Test Procedure\n\n"
        "> Synthetic notice for testing.\n\n"
        + "\n".join(sections)
    )


def _loaded_document(
    *,
    metadata: dict[str, object] | None = None,
    body: str | None = None,
    source_path: str = "fixture.md",
) -> LoadedMarkdownDocument:
    return LoadedMarkdownDocument(
        source_path=source_path,
        front_matter=VALID_METADATA.copy() if metadata is None else metadata,
        body=_valid_body() if body is None else body,
    )


def test_parses_all_sops_and_preserves_metadata_preamble_and_sections() -> None:
    parsed_documents = parse_documents(load_markdown_documents(SOP_DIRECTORY))

    assert len(parsed_documents) == 10
    for parsed in parsed_documents:
        assert parsed.metadata.synthetic is True
        assert parsed.metadata.fault_codes
        assert len(parsed.sections) == len(REQUIRED_SECTION_TITLES)
        assert [section.title for section in parsed.sections] == list(
            REQUIRED_SECTION_TITLES
        )
        assert "Synthetic demonstration content" in parsed.preamble
        assert all("---" not in section.text for section in parsed.sections)
    sop_010 = next(
        document
        for document in parsed_documents
        if document.metadata.document_id == "SOP-010"
    )
    assert sop_010.metadata.fault_codes == ["ERR-900"]


def test_rejects_missing_required_metadata_field() -> None:
    metadata = VALID_METADATA.copy()
    metadata.pop("revision")

    with pytest.raises(DocumentValidationError, match="revision"):
        parse_document(_loaded_document(metadata=metadata))


@pytest.mark.parametrize(
    ("field", "invalid_value"),
    [
        ("synthetic", "true"),
        ("fault_codes", "ERR-TEST"),
        ("keywords", [1, "valid"]),
        ("document_type", 12),
    ],
)
def test_rejects_metadata_with_invalid_types(
    field: str, invalid_value: object
) -> None:
    metadata = VALID_METADATA.copy()
    metadata[field] = invalid_value

    with pytest.raises(DocumentValidationError, match="invalid YAML metadata"):
        parse_document(_loaded_document(metadata=metadata))


@pytest.mark.parametrize("field", ["document_id", "title"])
def test_rejects_empty_document_identifier_or_title(field: str) -> None:
    metadata = VALID_METADATA.copy()
    metadata[field] = "   "

    with pytest.raises(DocumentValidationError, match="non-whitespace"):
        parse_document(_loaded_document(metadata=metadata))


def test_rejects_duplicate_document_ids_with_source_context() -> None:
    first = _loaded_document(source_path="first.md")
    second_metadata = VALID_METADATA.copy()
    second_metadata["title"] = "Second title"
    second = _loaded_document(
        metadata=second_metadata,
        source_path="second.md",
    )

    with pytest.raises(DocumentValidationError, match="first.md.*second.md"):
        parse_documents([first, second])


def test_preserves_unsectioned_preamble_text() -> None:
    parsed = parse_document(_loaded_document())

    assert "# SOP-TEST — Test Procedure" in parsed.preamble
    assert "Synthetic notice for testing" in parsed.preamble
    assert all("Synthetic notice" not in section.text for section in parsed.sections)


def test_rejects_missing_required_section() -> None:
    body = _valid_body().replace(
        "## 8. Related Documents\n\nContent for 8. Related Documents.\n", ""
    )

    with pytest.raises(DocumentValidationError, match="section headings"):
        parse_document(_loaded_document(body=body))


def test_rejects_unexpected_heading_structure() -> None:
    body = _valid_body().replace(
        "Content for 2. Symptoms and Detection.",
        "### Unexpected subsection\n\nContent for 2. Symptoms and Detection.",
    )

    with pytest.raises(DocumentValidationError, match="unexpected heading structure"):
        parse_document(_loaded_document(body=body))


def test_heading_like_text_inside_fenced_code_is_not_a_section() -> None:
    body = _valid_body().replace(
        "Content for 2. Symptoms and Detection.",
        "```markdown\n### Example heading\n```\n\n"
        "Content for 2. Symptoms and Detection.",
    )

    parsed = parse_document(_loaded_document(body=body))

    assert "### Example heading" in parsed.sections[1].text
