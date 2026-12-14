"""Unit tests for deterministic SOP retrieval orchestration."""

from collections.abc import Sequence

import pytest
from pydantic import ValidationError

from industrial_maintenance.knowledge.retrieval import (
    HybridSearchResult,
    MetadataFilters,
    MockHybridSearchBackend,
)
from industrial_maintenance.knowledge.sop_retrieval import (
    SOPRetrievalRequest,
    SOPRetrievalService,
)


def _result(
    chunk_id: str,
    *,
    score: float,
    content: str,
    fault_codes: list[str] | None = None,
) -> HybridSearchResult:
    return HybridSearchResult(
        chunk_id=chunk_id,
        document_id=f"doc-{chunk_id}",
        title=f"Title {chunk_id}",
        section="Inspection",
        content=content,
        score=score,
        equipment_type="milling_machine",
        document_type="troubleshooting",
        status="active",
        language="en",
        fault_codes=fault_codes,
        synthetic=True,
    )


def _request(**values: object) -> SOPRetrievalRequest:
    request_values: dict[str, object] = {
        "prediction_label": {"target": "Machine failure", "value": 1}
    }
    request_values.update(values)
    return SOPRetrievalRequest(**request_values)


class RecordingBackend:
    def __init__(
        self,
        results: Sequence[HybridSearchResult] = (),
        *,
        error: Exception | None = None,
    ) -> None:
        self.results = list(results)
        self.error = error
        self.calls: list[tuple[str, int, MetadataFilters | None]] = []

    def hybrid_search(
        self,
        query: str,
        *,
        top_k: int = 5,
        filters: MetadataFilters | None = None,
    ) -> list[HybridSearchResult]:
        self.calls.append((query, top_k, filters))
        if self.error is not None:
            raise self.error
        return self.results[:top_k]


def test_retrieves_for_positive_prediction_once_with_expected_query() -> None:
    results = [_result("chunk-1", score=0.91, content="Original SOP wording.")]
    backend = RecordingBackend(results)
    service = SOPRetrievalService(backend)

    response = service.retrieve(
        _request(
            fault_probability=0.83,
            sensor_observations=[
                {"name": "torque_nm", "value": 48.5, "unit": "Nm"},
                {"name": "rotational_speed_rpm", "value": 1200, "unit": "rpm"},
            ],
            top_k=3,
        )
    )

    expected_query = (
        "Machine failure=1; positive-class probability=0.83; "
        "sensor observations: rotational_speed_rpm=1200 rpm, torque_nm=48.5 Nm"
    )
    assert response.search_query == expected_query
    assert len(backend.calls) == 1
    assert backend.calls[0] == (expected_query, 3, None)


def test_equivalent_observation_orders_produce_the_same_query() -> None:
    service = SOPRetrievalService(RecordingBackend())
    observations = [
        {"name": "torque_nm", "value": 48.5, "unit": "Nm"},
        {"name": "rotational_speed_rpm", "value": 1200, "unit": "rpm"},
    ]

    first = service.retrieve(_request(sensor_observations=observations))
    second = service.retrieve(
        _request(sensor_observations=list(reversed(observations)))
    )

    assert first.search_query == second.search_query


def test_probability_is_included_only_when_supplied() -> None:
    service = SOPRetrievalService(RecordingBackend())

    without_probability = service.retrieve(_request())
    with_probability = service.retrieve(_request(fault_probability=0.75))

    assert without_probability.search_query == "Machine failure=1"
    assert with_probability.search_query == (
        "Machine failure=1; positive-class probability=0.75"
    )


@pytest.mark.parametrize("probability", [0, 1, 0.0, 1.0])
def test_probability_bounds_are_inclusive(probability: int | float) -> None:
    request = _request(fault_probability=probability)

    assert request.fault_probability == probability


def test_fault_codes_are_sorted_and_merged_into_existing_filters() -> None:
    backend = RecordingBackend()
    filters = MetadataFilters(
        equipment_type="milling_machine",
        document_type="troubleshooting",
        status="active",
        language="en",
        fault_codes=["ERR-002", "ERR-001"],
        synthetic=True,
    )
    service = SOPRetrievalService(backend)

    response = service.retrieve(
        _request(
            fault_codes=["ERR-003", "ERR-001"],
            filters=filters,
        )
    )

    assert response.search_query == (
        "Machine failure=1; fault codes: ERR-001, ERR-002, ERR-003"
    )
    actual_filters = backend.calls[0][2]
    assert actual_filters == MetadataFilters(
        equipment_type="milling_machine",
        document_type="troubleshooting",
        status="active",
        language="en",
        fault_codes=["ERR-001", "ERR-002", "ERR-003"],
        synthetic=True,
    )


def test_fault_codes_create_a_filter_without_adding_implicit_filters() -> None:
    backend = RecordingBackend()
    service = SOPRetrievalService(backend)

    service.retrieve(_request(fault_codes=["ERR-010", "ERR-002", "ERR-010"]))

    assert backend.calls[0][2] == MetadataFilters(fault_codes=["ERR-002", "ERR-010"])


def test_no_fault_codes_do_not_create_a_filter() -> None:
    backend = RecordingBackend()
    service = SOPRetrievalService(backend)

    service.retrieve(_request())

    assert backend.calls[0][2] is None


def test_filter_only_fault_codes_are_included_in_query_and_preserved() -> None:
    backend = RecordingBackend()
    filters = MetadataFilters(fault_codes=["ERR-002", "ERR-001"])

    response = SOPRetrievalService(backend).retrieve(_request(filters=filters))

    assert response.search_query == (
        "Machine failure=1; fault codes: ERR-001, ERR-002"
    )
    assert backend.calls[0][2] == filters


def test_existing_filters_are_preserved_without_fault_codes() -> None:
    backend = RecordingBackend()
    filters = MetadataFilters(
        equipment_type="milling_machine",
        status="active",
        synthetic=True,
    )

    SOPRetrievalService(backend).retrieve(_request(filters=filters))

    assert backend.calls[0][2] == filters


def test_retrieval_preserves_results_order_content_metadata_and_scores() -> None:
    results = [
        _result(
            "chunk-2",
            score=0.77,
            content="Original second passage.",
            fault_codes=["ERR-002"],
        ),
        _result(
            "chunk-1",
            score=0.91,
            content="Original first passage.",
            fault_codes=["ERR-001"],
        ),
    ]
    response = SOPRetrievalService(RecordingBackend(results)).retrieve(_request())

    assert response.chunks == results
    assert response.chunks[0] is results[0]
    assert [chunk.content for chunk in response.chunks] == [
        "Original second passage.",
        "Original first passage.",
    ]
    assert [chunk.score for chunk in response.chunks] == [0.77, 0.91]
    assert response.chunks[0].fault_codes == ["ERR-002"]
    assert response.chunks[0].equipment_type == "milling_machine"


def test_empty_backend_results_return_empty_chunks() -> None:
    response = SOPRetrievalService(MockHybridSearchBackend([])).retrieve(_request())

    assert response.search_query == "Machine failure=1"
    assert response.chunks == []


def test_prediction_label_zero_is_rejected() -> None:
    with pytest.raises(ValidationError, match="requires Machine failure = 1"):
        _request(prediction_label={"target": "Machine failure", "value": 0})


def test_prediction_target_must_be_machine_failure() -> None:
    with pytest.raises(ValidationError):
        _request(prediction_label={"target": "TWF", "value": 1})


def test_request_is_revalidated_before_calling_backend() -> None:
    backend = RecordingBackend()
    request = _request()
    request.top_k = 0

    with pytest.raises(ValidationError):
        SOPRetrievalService(backend).retrieve(request)

    assert backend.calls == []


@pytest.mark.parametrize("probability", [-0.01, 1.01, float("nan"), float("inf")])
def test_invalid_probabilities_are_rejected(probability: float) -> None:
    with pytest.raises(ValidationError):
        _request(fault_probability=probability)


def test_duplicate_observation_names_are_rejected() -> None:
    with pytest.raises(ValidationError, match="names must be unique"):
        _request(
            sensor_observations=[
                {"name": "torque_nm", "value": 10},
                {"name": "torque_nm", "value": 20},
            ]
        )


@pytest.mark.parametrize("top_k", [0, -1, True, 1.5])
def test_invalid_top_k_values_are_rejected(top_k: int | float) -> None:
    with pytest.raises(ValidationError):
        _request(top_k=top_k)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_numeric_observations_are_rejected(value: float) -> None:
    with pytest.raises(ValidationError, match="must be finite"):
        _request(sensor_observations=[{"name": "temperature_k", "value": value}])


def test_backend_exception_is_propagated() -> None:
    error = RuntimeError("retrieval backend unavailable")
    service = SOPRetrievalService(RecordingBackend(error=error))

    with pytest.raises(RuntimeError, match="retrieval backend unavailable") as raised:
        service.retrieve(_request())

    assert raised.value is error
