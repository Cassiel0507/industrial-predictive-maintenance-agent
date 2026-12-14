"""Validate SOP metadata and extract the established Markdown section structure."""

import re
from dataclasses import dataclass

from pydantic import ValidationError

from industrial_maintenance.knowledge.models import (
    DocumentMetadata,
    DocumentSection,
    LoadedMarkdownDocument,
    ParsedDocument,
)

REQUIRED_SECTION_TITLES = (
    "1. Purpose and Scope",
    "2. Symptoms and Detection",
    "3. Possible Causes",
    "4. Troubleshooting Procedure",
    "5. Recommended Corrective Actions",
    "6. Escalation Conditions",
    "7. Verification After Maintenance",
    "8. Related Documents",
)

_ATX_HEADING_PATTERN = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*))?$")
_FENCE_PATTERN = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_SETEXT_HEADING_PATTERN = re.compile(r"^ {0,3}(?:=+|-+)[ \t]*$")


class DocumentValidationError(ValueError):
    """Report invalid metadata, section structure, or duplicate document IDs."""


@dataclass(frozen=True)
class _Heading:
    level: int
    title: str
    start: int
    end: int
    line_number: int


def parse_document(document: LoadedMarkdownDocument) -> ParsedDocument:
    """Validate front matter and preserve all preamble and required section text."""
    try:
        metadata = DocumentMetadata.model_validate(document.front_matter)
    except ValidationError as error:
        raise DocumentValidationError(
            f"{document.source_path}: invalid YAML metadata: {error}"
        ) from error

    preamble, sections = _parse_sections(document.body, document.source_path)
    return ParsedDocument(
        metadata=metadata,
        source_path=document.source_path,
        preamble=preamble,
        sections=sections,
    )


def parse_documents(
    documents: list[LoadedMarkdownDocument],
) -> list[ParsedDocument]:
    """Parse a corpus and reject repeated document IDs with both source paths."""
    parsed_documents: list[ParsedDocument] = []
    paths_by_id: dict[str, str] = {}
    for document in documents:
        parsed = parse_document(document)
        document_id = parsed.metadata.document_id
        previous_path = paths_by_id.get(document_id)
        if previous_path is not None:
            raise DocumentValidationError(
                f"Duplicate document_id {document_id!r} in "
                f"{previous_path!r} and {parsed.source_path!r}."
            )
        paths_by_id[document_id] = parsed.source_path
        parsed_documents.append(parsed)
    return parsed_documents


def _parse_sections(
    body: str, source_path: str
) -> tuple[str, list[DocumentSection]]:
    headings = _find_headings(body)
    section_headings = [heading for heading in headings if heading.level == 2]
    if not section_headings:
        raise DocumentValidationError(
            f"{source_path}: no level-two SOP section headings were found."
        )

    first_section_start = section_headings[0].start
    preamble_headings = [
        heading
        for heading in headings
        if heading.level == 1 and heading.start < first_section_start
    ]
    unexpected_headings = [
        heading
        for heading in headings
        if heading.level != 2
        and not (heading.level == 1 and heading in preamble_headings)
    ]
    if len(preamble_headings) > 1:
        unexpected_headings.extend(preamble_headings[1:])
    if unexpected_headings:
        details = ", ".join(
            f"line {heading.line_number}: level-{heading.level} "
            f"{heading.title!r}"
            for heading in unexpected_headings
        )
        raise DocumentValidationError(
            f"{source_path}: unexpected heading structure ({details})."
        )

    actual_titles = [heading.title for heading in section_headings]
    if actual_titles != list(REQUIRED_SECTION_TITLES):
        missing = [
            title for title in REQUIRED_SECTION_TITLES if title not in actual_titles
        ]
        unexpected = [
            title for title in actual_titles if title not in REQUIRED_SECTION_TITLES
        ]
        raise DocumentValidationError(
            f"{source_path}: section headings must appear once in the required "
            f"order. Missing: {missing}; unexpected or out of order: {unexpected}; "
            f"found: {actual_titles}."
        )

    preamble = body[:first_section_start]
    sections: list[DocumentSection] = []
    for index, heading in enumerate(section_headings):
        next_start = (
            section_headings[index + 1].start
            if index + 1 < len(section_headings)
            else len(body)
        )
        section_text = body[heading.end : next_start]
        if not section_text.strip():
            raise DocumentValidationError(
                f"{source_path}: section {heading.title!r} has no content."
            )
        sections.append(DocumentSection(title=heading.title, text=section_text))
    return preamble, sections


def _find_headings(markdown: str) -> list[_Heading]:
    headings: list[_Heading] = []
    offset = 0
    fence_character: str | None = None
    fence_length = 0

    for line_number, line in enumerate(markdown.splitlines(keepends=True), start=1):
        line_content = line.rstrip("\r\n")
        fence_match = _FENCE_PATTERN.match(line_content)
        if fence_character is not None:
            if (
                fence_match is not None
                and fence_match.group(1)[0] == fence_character
                and len(fence_match.group(1)) >= fence_length
                and not line_content[fence_match.end() :].strip()
            ):
                fence_character = None
                fence_length = 0
        elif fence_match is not None:
            fence_character = fence_match.group(1)[0]
            fence_length = len(fence_match.group(1))
        else:
            heading_match = _ATX_HEADING_PATTERN.match(line_content)
            if heading_match is not None:
                raw_title = heading_match.group(2) or ""
                title = re.sub(r"[ \t]+#+[ \t]*$", "", raw_title).strip()
                headings.append(
                    _Heading(
                        level=len(heading_match.group(1)),
                        title=title,
                        start=offset,
                        end=offset + len(line),
                        line_number=line_number,
                    )
                )
            elif _SETEXT_HEADING_PATTERN.match(line_content):
                headings.append(
                    _Heading(
                        level=0,
                        title="setext-style heading",
                        start=offset,
                        end=offset + len(line),
                        line_number=line_number,
                    )
                )
        offset += len(line)
    return headings
