"""Typed, serializable representations for local SOP ingestion and chunking."""

from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictStr,
    field_validator,
)


class LoadedMarkdownDocument(BaseModel):
    """Markdown source after front matter has been separated from its body."""

    model_config = ConfigDict(extra="forbid", strict=True)

    source_path: StrictStr
    front_matter: dict[str, Any]
    body: StrictStr


class DocumentMetadata(BaseModel):
    """Validated metadata preserved from a SOP's YAML front matter."""

    model_config = ConfigDict(extra="forbid", strict=True)

    document_id: StrictStr
    title: StrictStr
    document_type: StrictStr
    equipment_type: StrictStr
    revision: StrictStr
    status: StrictStr
    language: StrictStr
    synthetic: StrictBool
    fault_codes: list[StrictStr]
    keywords: list[StrictStr]

    @field_validator("document_id", "title")
    @classmethod
    def require_nonempty_text(cls, value: str) -> str:
        """Reject whitespace-only identifiers and titles without changing values."""
        if not value.strip():
            raise ValueError("must contain non-whitespace text")
        return value


class DocumentSection(BaseModel):
    """A heading and its original Markdown content."""

    model_config = ConfigDict(extra="forbid", strict=True)

    title: StrictStr
    text: StrictStr


class ParsedDocument(BaseModel):
    """A validated SOP with its original metadata, preamble, and sections."""

    model_config = ConfigDict(extra="forbid", strict=True)

    metadata: DocumentMetadata
    source_path: StrictStr
    preamble: StrictStr
    sections: list[DocumentSection]


class DocumentChunk(BaseModel):
    """A deterministic section-aware passage with source and metadata traceability."""

    model_config = ConfigDict(extra="forbid", strict=True)

    chunk_id: StrictStr
    document_id: StrictStr
    document_title: StrictStr
    document_type: StrictStr
    equipment_type: StrictStr
    section_title: StrictStr
    chunk_index: int = Field(ge=1)
    text: StrictStr
    fault_codes: list[StrictStr]
    keywords: list[StrictStr]
    revision: StrictStr
    status: StrictStr
    language: StrictStr
    synthetic: StrictBool
    source_path: StrictStr
    overlap_word_count: int = Field(ge=0)

    @field_validator("chunk_id", "text")
    @classmethod
    def require_nonempty_text(cls, value: str) -> str:
        """Reject empty chunk identifiers or content."""
        if not value.strip():
            raise ValueError("must contain non-whitespace text")
        return value
