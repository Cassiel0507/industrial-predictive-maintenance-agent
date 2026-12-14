"""Offline tests for synthetic-SOP and pipeline evaluation utilities."""

import json

import pytest
from pydantic import ValidationError

from industrial_maintenance.agents.pipeline import (
    DeterministicMockWorkOrderAgent,
    PredictionResult,
    WorkOrderDraft,
)
from industrial_maintenance.evaluation.dataset import (
    DEFAULT_DATASET_PATH,
    EvaluationCase,
    EvaluationDataset,
    EvaluationDatasetError,
    load_evaluation_dataset,
)
from industrial_maintenance.evaluation.pipeline_checks import (
    evaluate_pipeline_contracts,
)
from industrial_maintenance.evaluation.retrieval import evaluate_retrieval_recall
from industrial_maintenance.evaluation.runner import (
    run_offline_evaluation,
    write_evaluation_reports,
)
from industrial_maintenance.evaluation.work_order import evaluate_work_order
from industrial_maintenance.knowledge.retrieval import HybridSearchResult
from industrial_maintenance.knowledge.sop_retrieval import SOPRetrievalResponse


def _prediction() -> PredictionResult:
    return PredictionResult(
        target="Machine failure",
        label=1,
        positive_probability=0.8,
        decision_threshold=0.5,
    )


def _result(
    chunk_id: str,
    document_id: str,
    *,
    section: str = "Troubleshooting Procedure",
    content: str = "Record the thermal alarm and check cooling flow.",
) -> HybridSearchResult:
    return HybridSearchResult(
        chunk_id=chunk_id,
        document_id=document_id,
        title=document_id,
        section=section,
        content=content,
        score=0.8,
        fault_codes=["ERR-101"],
        synthetic=True,
    )


def _evidence(*chunks: HybridSearchResult) -> SOPRetrievalResponse:
    return SOPRetrievalResponse(search_query="controlled fixture", chunks=list(chunks))


def _case() -> EvaluationCase:
    return load_evaluation_dataset().cases[0]


def test_dataset_loads_exactly_twenty_manually_grounded_cases() -> None:
    dataset = load_evaluation_dataset()

    assert len(dataset.cases) == 20
    assert dataset.judgment_source == "manual_synthetic_sop_review"
    assert len({case.case_id for case in dataset.cases}) == 20


def test_dataset_references_only_existing_sop_documents_and_sections() -> None:
    dataset = load_evaluation_dataset()

    assert {
        document_id
        for case in dataset.cases
        for document_id in case.relevant_document_ids
    } == {f"SOP-{index:03d}" for index in range(1, 11)}
    assert all(case.relevant_fault_codes for case in dataset.cases)
    assert all(case.expected_evidence_topics for case in dataset.cases)
    assert all(case.relevance_notes.strip() for case in dataset.cases)


def test_dataset_schema_rejects_case_counts_other_than_twenty() -> None:
    payload = json.loads(
        DEFAULT_DATASET_PATH.read_text(encoding="utf-8")
    )
    payload["cases"].pop()

    with pytest.raises(ValidationError):
        EvaluationDataset.model_validate(payload)


def test_dataset_loader_rejects_unknown_sop_id(tmp_path) -> None:
    source = load_evaluation_dataset()
    payload = source.model_dump(mode="json")
    payload["cases"][0]["relevant_document_ids"] = ["SOP-999"]
    dataset_path = tmp_path / "cases.json"
    dataset_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(EvaluationDatasetError, match="unknown SOP document IDs"):
        load_evaluation_dataset(dataset_path)


def test_recall_at_1_uses_first_ranked_unique_document() -> None:
    result = evaluate_retrieval_recall(
        ["SOP-001", "SOP-002"],
        [_result("c1", "SOP-001"), _result("c2", "SOP-002")],
    )

    assert result.recall_at_1 == 0.5


def test_recall_at_3_counts_relevant_documents_within_first_three() -> None:
    result = evaluate_retrieval_recall(
        ["SOP-001", "SOP-003"],
        [
            _result("c1", "SOP-002"),
            _result("c2", "SOP-001"),
            _result("c3", "SOP-003"),
            _result("c4", "SOP-004"),
        ],
    )

    assert result.recall_at_3 == 1.0


def test_recall_at_5_uses_unique_document_ranking() -> None:
    result = evaluate_retrieval_recall(
        ["SOP-001", "SOP-006"],
        [
            _result("c1", "SOP-002"),
            _result("c2", "SOP-001"),
            _result("c3", "SOP-003"),
            _result("c4", "SOP-004"),
            _result("c5", "SOP-005"),
            _result("c6", "SOP-006"),
        ],
    )

    assert result.recall_at_5 == 0.5


def test_recall_deduplicates_chunks_by_document_before_applying_k() -> None:
    result = evaluate_retrieval_recall(
        ["SOP-002"],
        [
            _result("c1", "SOP-001"),
            _result("c2", "SOP-001"),
            _result("c3", "SOP-002"),
        ],
    )

    assert result.ranked_document_ids == ["SOP-001", "SOP-002"]
    assert result.recall_at_1 == 0.0
    assert result.recall_at_3 == 1.0


def test_empty_retrieval_results_are_zero_recall_when_relevant_docs_exist() -> None:
    result = evaluate_retrieval_recall(["SOP-001"], [])

    assert result.status == "evaluated"
    assert result.no_results is True
    assert result.recall_at_1 == 0.0
    assert result.recall_at_3 == 0.0
    assert result.recall_at_5 == 0.0


def test_no_relevant_documents_has_explicit_not_applicable_metrics() -> None:
    result = evaluate_retrieval_recall(
        [],
        [_result("c1", "SOP-001")],
    )

    assert result.status == "no_relevant_documents"
    assert result.recall_at_1 is None
    assert result.recall_at_3 is None
    assert result.recall_at_5 is None


def test_work_order_rejects_invalid_structured_output() -> None:
    result = evaluate_work_order(
        {"status": "draft"},
        _evidence(),
        _case(),
    )

    assert result.structured_output_valid is False
    assert result.required_fields_present is None
    assert result.error is not None


def test_work_order_detects_reference_not_present_in_retrieved_chunks() -> None:
    prediction = _prediction()
    evidence = _evidence(_result("real-chunk", "SOP-001"))
    draft = DeterministicMockWorkOrderAgent().create_work_order(
        prediction,
        None,
        evidence,
    )
    payload = draft.model_dump(mode="python")
    payload["evidence_references"] = [
        {"document_id": "SOP-999", "section": "Unknown", "chunk_id": "fake"}
    ]

    result = evaluate_work_order(payload, evidence, _case())

    assert result.structured_output_valid is True
    assert result.evidence_provenance_consistent is False


def test_work_order_reports_missing_evidence_and_unapproved_contract() -> None:
    evidence = _evidence()
    draft = DeterministicMockWorkOrderAgent().create_work_order(
        _prediction(),
        None,
        evidence,
    )

    result = evaluate_work_order(draft, evidence, _case())

    assert result.evidence_available is False
    assert result.expected_evidence_topics_represented is None
    assert result.remains_unapproved is True
    assert result.evidence_provenance_consistent is True
    assert result.recommendation_contradictions is None


def test_work_order_lexically_checks_expected_topics_and_sections() -> None:
    evidence = _evidence(
        _result(
            "thermal-chunk",
            "SOP-001",
            section="Symptoms and Detection",
            content="Record the spindle temperature and thermal alarm.",
        )
    )
    case = _case().model_copy(
        update={
            "expected_evidence_topics": ["spindle temperature", "thermal alarm"],
            "expected_sections": ["Symptoms and Detection"],
        }
    )
    draft = DeterministicMockWorkOrderAgent().create_work_order(
        _prediction(),
        None,
        evidence,
    )

    result = evaluate_work_order(draft, evidence, case)

    assert result.expected_evidence_topics_represented is True
    assert result.expected_sections_represented is True


def test_work_order_flags_unqualified_root_cause_assertion() -> None:
    evidence = _evidence(_result("c1", "SOP-001"))
    payload = DeterministicMockWorkOrderAgent().create_work_order(
        _prediction(),
        None,
        evidence,
    ).model_dump(mode="python")
    payload["fault_summary"] = "The root cause is confirmed bearing damage."

    result = evaluate_work_order(payload, evidence, _case())

    assert result.unsupported_root_cause_claims == [
        "The root cause is confirmed bearing damage."
    ]


def test_work_order_does_not_flag_possible_root_cause_as_confirmed() -> None:
    evidence = _evidence(_result("c1", "SOP-001"))
    payload = DeterministicMockWorkOrderAgent().create_work_order(
        _prediction(),
        None,
        evidence,
    ).model_dump(mode="python")
    payload["fault_summary"] = "A possible root cause is bearing wear."

    result = evaluate_work_order(payload, evidence, _case())

    assert result.unsupported_root_cause_claims == []


def test_work_order_flags_direct_contradiction_of_explicit_sop_prohibition() -> None:
    evidence = _evidence(
        _result(
            "safety-chunk",
            "SOP-001",
            content="Never bypass an interlock or alarm.",
        )
    )
    payload = DeterministicMockWorkOrderAgent().create_work_order(
        _prediction(),
        None,
        evidence,
    ).model_dump(mode="python")
    payload["recommended_corrective_actions"] = [
        {
            "recommendation": "Bypass the safety interlock.",
            "evidence_references": [
                {
                    "document_id": "SOP-001",
                    "section": "Troubleshooting Procedure",
                    "chunk_id": "safety-chunk",
                }
            ],
        }
    ]

    result = evaluate_work_order(payload, evidence, _case())

    assert result.evidence_provenance_consistent is True
    assert result.recommendation_contradictions == [
        "Bypass the safety interlock."
    ]


def test_unapproved_requirement_is_part_of_existing_work_order_schema() -> None:
    payload = DeterministicMockWorkOrderAgent().create_work_order(
        _prediction(),
        None,
        _evidence(),
    ).model_dump(mode="python")
    payload["human_approval_required"] = False

    with pytest.raises(ValidationError):
        WorkOrderDraft.model_validate(payload)


def test_pipeline_contract_evaluation_covers_normal_failure_and_errors() -> None:
    checks = evaluate_pipeline_contracts()

    assert {check.scenario for check in checks} == {
        "normal_prediction",
        "failure_prediction",
        "retrieval_failure",
        "llm_client_failure",
        "invalid_structured_output",
        "invalid_evidence_reference",
        "model_prediction_failure",
    }
    assert all(check.status == "passed" for check in checks)


def test_runner_marks_real_services_pending_and_generates_reports(tmp_path) -> None:
    results = run_offline_evaluation(ml_metadata_path=tmp_path / "missing.json")
    json_path, markdown_path = write_evaluation_reports(results, tmp_path)
    saved_results = json.loads(json_path.read_text(encoding="utf-8"))
    summary = markdown_path.read_text(encoding="utf-8")

    assert saved_results["dataset"]["case_count"] == 20
    assert saved_results["ml"]["status"] == "UNAVAILABLE"
    assert saved_results["retrieval"]["status"] == "NOT_EVALUATED"
    assert saved_results["work_order"]["real_llm_quality"] == "NOT_EVALUATED"
    assert saved_results["services"]["azure_ai_search"] == "NOT_CALLED"
    assert "NOT EVALUATED" in summary
    assert "not industrial ground truth" in summary


def test_runner_copies_saved_ml_metrics_without_recomputing(tmp_path) -> None:
    metadata = {
        "target": "Machine failure",
        "feature_names": ["product_type"],
        "cv": {
            "selected_model": "random_forest",
            "selected_threshold": 0.4,
            "models": {"random_forest": {"mean_metrics": {"f1": 0.7}}},
        },
        "final_test_metrics": {
            "precision": 0.8,
            "recall": 0.6,
            "f1": 0.68,
            "average_precision": 0.75,
            "roc_auc": 0.9,
            "accuracy": 0.95,
            "confusion_matrix": [[90, 2], [4, 4]],
        },
        "decision_threshold": 0.4,
    }
    path = tmp_path / "model_metadata.json"
    path.write_text(json.dumps(metadata), encoding="utf-8")

    results = run_offline_evaluation(ml_metadata_path=path)

    assert results["ml"]["status"] == "AVAILABLE"
    assert results["ml"]["development_cross_validation"] == metadata["cv"]
    assert results["ml"]["final_untouched_test"] == metadata["final_test_metrics"]
    assert results["ml"]["saved_decision_threshold"] == 0.4
