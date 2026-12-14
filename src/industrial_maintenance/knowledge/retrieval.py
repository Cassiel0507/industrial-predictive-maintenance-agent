"""Typed hybrid-retrieval contract and deterministic offline test adapter."""

import math
from collections.abc import Sequence
from typing import Protocol

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictStr,
    field_validator,
)


class MetadataFilters(BaseModel):
    """Validated filter fields supported by the prepared SOP search schema."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
    )

    equipment_type: StrictStr | None = None
    document_type: StrictStr | None = None
    status: StrictStr | None = None
    language: StrictStr | None = None
    fault_codes: list[StrictStr] | None = Field(default=None, min_length=1)
    synthetic: StrictBool | None = None

    @field_validator(
        "equipment_type",
        "document_type",
        "status",
        "language",
    )
    @classmethod
    def reject_empty_string_filters(cls, value: str | None) -> str | None:
        if value is not None and not value:
            raise ValueError("filter values must not be empty")
        return value

    @field_validator("fault_codes")
    @classmethod
    def reject_empty_fault_codes(
        cls, value: list[str] | None
    ) -> list[str] | None:
        if value is not None and any(not code for code in value):
            raise ValueError("fault code filters must not contain empty strings")
        return value


class HybridSearchResult(BaseModel):
    """One retrieved SOP chunk with its Azure-compatible combined score."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
    )

    chunk_id: StrictStr = Field(min_length=1)
    document_id: StrictStr = Field(min_length=1)
    title: StrictStr = Field(min_length=1)
    section: StrictStr = Field(min_length=1)
    content: StrictStr = Field(min_length=1)
    score: float = Field(ge=0)
    equipment_type: StrictStr | None = None
    document_type: StrictStr | None = None
    status: StrictStr | None = None
    language: StrictStr | None = None
    fault_codes: list[StrictStr] | None = None
    synthetic: StrictBool | None = None

    @field_validator("score")
    @classmethod
    def require_finite_score(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("score must be finite")
        return value


class HybridSearchBackend(Protocol):
    """One combined keyword-plus-vector search operation using server-side RRF."""

    def hybrid_search(
        self,
        query: str,
        *,
        top_k: int = 5,
        filters: MetadataFilters | None = None,
    ) -> list[HybridSearchResult]:
        """Return results from one hybrid query, with optional metadata filters."""
        ...


def build_odata_filter(filters: MetadataFilters | None) -> str | None:
    """Create a safe OData filter from validated, schema-backed fields."""
    if filters is None:
        return None
    if not isinstance(filters, MetadataFilters):
        raise TypeError("filters must be a MetadataFilters instance")

    clauses: list[str] = []
    for field_name in ("equipment_type", "document_type", "status", "language"):
        value = getattr(filters, field_name)
        if value is not None:
            clauses.append(f"{field_name} eq {_odata_string(value)}")

    if filters.fault_codes is not None:
        fault_code_checks = " or ".join(
            f"code eq {_odata_string(code)}" for code in filters.fault_codes
        )
        clauses.append(f"fault_codes/any(code: {fault_code_checks})")

    if filters.synthetic is not None:
        clauses.append(f"synthetic eq {str(filters.synthetic).lower()}")

    return " and ".join(clauses) or None


class MockHybridSearchBackend:
    """Fixture adapter preserving supplied order and scores without searching."""

    def __init__(self, records: Sequence[HybridSearchResult]) -> None:
        if any(not isinstance(record, HybridSearchResult) for record in records):
            raise TypeError("records must contain HybridSearchResult instances")
        chunk_ids = [record.chunk_id for record in records]
        if len(set(chunk_ids)) != len(chunk_ids):
            raise ValueError("mock search records must have unique chunk_id values")
        self._records = tuple(records)

    def hybrid_search(
        self,
        query: str,
        *,
        top_k: int = 5,
        filters: MetadataFilters | None = None,
    ) -> list[HybridSearchResult]:
        """Return fixture records in their given order, optionally filtered.

        ``query`` is checked for non-empty input but does not affect the mock
        results. The adapter performs no similarity scoring or RRF.
        """
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be a non-empty string")
        if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k < 1:
            raise ValueError("top_k must be a positive integer")
        if filters is not None and not isinstance(filters, MetadataFilters):
            raise TypeError("filters must be a MetadataFilters instance")

        matching_records = (
            record
            for record in self._records
            if _matches_filters(record, filters)
        )
        return list(matching_records)[:top_k]


def _odata_string(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _matches_filters(
    result: HybridSearchResult,
    filters: MetadataFilters | None,
) -> bool:
    if filters is None:
        return True

    for field_name in ("equipment_type", "document_type", "status", "language"):
        expected = getattr(filters, field_name)
        if expected is not None and getattr(result, field_name) != expected:
            return False

    if filters.fault_codes is not None:
        result_codes = set(result.fault_codes or [])
        if result_codes.isdisjoint(filters.fault_codes):
            return False

    return filters.synthetic is None or result.synthetic == filters.synthetic
