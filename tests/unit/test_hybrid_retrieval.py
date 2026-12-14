"""Offline contract tests for hybrid retrieval filters and mock adapter."""

import pytest
from pydantic import ValidationError

from industrial_maintenance.knowledge.retrieval import (
    HybridSearchResult,
    MetadataFilters,
    MockHybridSearchBackend,
    build_odata_filter,
)


def _result(
    chunk_id: str,
    *,
    equipment_type: str = "CNC milling machine",
    fault_codes: list[str] | None = None,
    synthetic: bool = True,
) -> HybridSearchResult:
    return HybridSearchResult(
        chunk_id=chunk_id,
        document_id="SOP-001",
        title="Spindle procedure",
        section="Troubleshooting Procedure",
        content=f"Prepared content for {chunk_id}.",
        score=0.25,
        equipment_type=equipment_type,
        document_type="troubleshooting",
        status="active",
        language="en",
        fault_codes=fault_codes or ["ERR-001"],
        synthetic=synthetic,
    )


def test_filter_values_are_schema_backed_and_odata_strings_are_escaped() -> None:
    filters = MetadataFilters(
        equipment_type="CNC ' OR true eq true --",
        fault_codes=["ERR-001", "ERR'002"],
        synthetic=True,
    )

    assert build_odata_filter(filters) == (
        "equipment_type eq 'CNC '' OR true eq true --' and "
        "fault_codes/any(code: code eq 'ERR-001' or code eq 'ERR''002') and "
        "synthetic eq true"
    )
    assert build_odata_filter(None) is None


def test_metadata_filters_reject_unknown_and_empty_values() -> None:
    with pytest.raises(ValidationError):
        MetadataFilters(unknown_field="not in the schema")
    with pytest.raises(ValidationError):
        MetadataFilters(status=" ")
    with pytest.raises(ValidationError):
        MetadataFilters(fault_codes=[])


def test_mock_returns_prepared_records_in_order_and_does_not_rank_by_query() -> None:
    records = [_result(f"SOP-001-C{index:04d}") for index in range(1, 7)]
    backend = MockHybridSearchBackend(records)

    first = backend.hybrid_search("unrelated query", top_k=2)
    second = backend.hybrid_search("different query", top_k=2)

    assert first == records[:2]
    assert second == first
    assert first[0].score == records[0].score


def test_mock_applies_filters_before_the_result_limit() -> None:
    records = [
        _result("C1", fault_codes=["ERR-001"]),
        _result("C2", equipment_type="lathe"),
        _result("C3", fault_codes=["ERR-003"]),
        _result("C4", synthetic=False),
    ]
    backend = MockHybridSearchBackend(records)

    results = backend.hybrid_search(
        "spindle",
        top_k=2,
        filters=MetadataFilters(
            equipment_type="CNC milling machine",
            fault_codes=["ERR-003"],
            synthetic=True,
        ),
    )

    assert [result.chunk_id for result in results] == ["C3"]


@pytest.mark.parametrize("top_k", [0, -1, True, 1.5])
def test_mock_rejects_invalid_result_limits(top_k: int | float) -> None:
    backend = MockHybridSearchBackend([])

    with pytest.raises(ValueError, match="top_k"):
        backend.hybrid_search("maintenance", top_k=top_k)  # type: ignore[arg-type]


def test_mock_rejects_empty_query_and_duplicate_fixture_ids() -> None:
    with pytest.raises(ValueError, match="query"):
        MockHybridSearchBackend([]).hybrid_search("  ")
    with pytest.raises(ValueError, match="unique"):
        MockHybridSearchBackend([_result("duplicate"), _result("duplicate")])
