"""Run safe offline evaluation checks and write JSON/Markdown reports."""

import json
from pathlib import Path
from typing import Any

from industrial_maintenance.agents.pipeline import (
    DeterministicMockWorkOrderAgent,
    PredictionResult,
)
from industrial_maintenance.evaluation.dataset import (
    DEFAULT_DATASET_PATH,
    DEFAULT_SOP_DIRECTORY,
    load_evaluation_dataset,
)
from industrial_maintenance.evaluation.pipeline_checks import (
    evaluate_pipeline_contracts,
)
from industrial_maintenance.evaluation.work_order import evaluate_work_order
from industrial_maintenance.knowledge.sop_retrieval import SOPRetrievalResponse
from industrial_maintenance.ml.dataset import FEATURE_NAMES, TARGET_NAME

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUTPUT_DIRECTORY = _PROJECT_ROOT / "reports" / "evaluation"
DEFAULT_ML_METADATA_PATH = (
    _PROJECT_ROOT / "reports" / "ml" / "model_metadata.json"
)


def run_offline_evaluation(
    *,
    dataset_path: str | Path = DEFAULT_DATASET_PATH,
    sop_directory: str | Path = DEFAULT_SOP_DIRECTORY,
    ml_metadata_path: str | Path = DEFAULT_ML_METADATA_PATH,
) -> dict[str, Any]:
    """Execute local contract checks without retrieval, model, or LLM services."""
    dataset = load_evaluation_dataset(dataset_path, sop_directory=sop_directory)
    ml_results = _load_ml_results(Path(ml_metadata_path))
    empty_evidence = SOPRetrievalResponse(
        search_query="offline deterministic work-order contract fixture",
        chunks=[],
    )
    fixture_prediction = PredictionResult(
        target="Machine failure",
        label=1,
        positive_probability=0.8,
        decision_threshold=0.5,
    )
    fixture_draft = DeterministicMockWorkOrderAgent().create_work_order(
        fixture_prediction,
        None,
        empty_evidence,
    )
    work_order_check = evaluate_work_order(
        fixture_draft,
        empty_evidence,
        dataset.cases[0],
    )
    end_to_end_checks = evaluate_pipeline_contracts()
    return {
        "evaluation_version": "1.0",
        "scope": (
            "Offline evaluation preparation only. Synthetic SOP judgments are "
            "not industrial ground truth."
        ),
        "dataset": {
            "path": _display_path(Path(dataset_path)),
            "case_count": len(dataset.cases),
            "judgment_source": dataset.judgment_source,
            "notes": dataset.notes,
        },
        "ml": ml_results,
        "retrieval": {
            "status": "NOT_EVALUATED",
            "metrics_implemented": ["Recall@1", "Recall@3", "Recall@5"],
            "relevance_unit": "unique SOP document ID",
            "reason": (
                "The local MockHybridSearchBackend preserves fixture order and "
                "does not produce meaningful search rankings. No retrieval "
                "results were used to calculate performance metrics."
            ),
            "real_azure_ai_search_quality": "PENDING",
        },
        "work_order": {
            "status": "OFFLINE_CONTRACT_CHECK_EXECUTED",
            "fixture": "DeterministicMockWorkOrderAgent with empty SOP evidence",
            "checks": work_order_check.model_dump(mode="json"),
            "manual_content_review": "PENDING",
            "real_llm_quality": "NOT_EVALUATED",
            "limitations": (
                "Rule-based checks cover schema, provenance, selected explicit "
                "claims, and lexical topic presence. They do not establish "
                "semantic correctness or replace qualified manual review."
            ),
        },
        "end_to_end": {
            "status": "MOCKED_PIPELINE_CONTRACT_CHECKS_EXECUTED",
            "checks": [
                check.model_dump(mode="json") for check in end_to_end_checks
            ],
            "real_model_quality": "NOT_EVALUATED",
        },
        "services": {
            "azure_ai_search": "NOT_CALLED",
            "azure_ai_foundry_or_llm": "NOT_CALLED",
            "snowflake": "NOT_CALLED",
            "external_network": "NOT_USED",
        },
        "features": list(FEATURE_NAMES),
        "target": TARGET_NAME,
    }


def write_evaluation_reports(
    results: dict[str, Any],
    output_directory: str | Path = DEFAULT_OUTPUT_DIRECTORY,
) -> tuple[Path, Path]:
    """Write deterministic machine-readable JSON and a concise Markdown summary."""
    output_path = Path(output_directory)
    output_path.mkdir(parents=True, exist_ok=True)
    json_path = output_path / "evaluation_results.json"
    markdown_path = output_path / "evaluation_summary.md"
    json_path.write_text(
        json.dumps(results, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    markdown_path.write_text(_render_markdown(results), encoding="utf-8")
    return json_path, markdown_path


def _load_ml_results(metadata_path: Path) -> dict[str, Any]:
    if not metadata_path.is_file():
        return {
            "status": "UNAVAILABLE",
            "metadata_source": _display_path(metadata_path),
            "development_cross_validation": None,
            "development_cross_validation_status": "UNAVAILABLE",
            "final_untouched_test": None,
            "final_untouched_test_status": "UNAVAILABLE",
            "model_identity": None,
            "saved_decision_threshold": None,
            "features": list(FEATURE_NAMES),
            "target": TARGET_NAME,
            "note": (
                "Task 3.2 model_metadata.json was not found. No model was "
                "retrained and no missing metric was estimated."
            ),
        }

    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(
            f"Could not read saved ML metadata {metadata_path}: {error}"
        ) from error
    if not isinstance(metadata, dict):
        raise ValueError(f"Saved ML metadata must be a JSON object: {metadata_path}")

    cv_results = metadata.get("cv")
    if not isinstance(cv_results, dict):
        cv_results = None
    final_test_metrics = metadata.get("final_test_metrics")
    if not isinstance(final_test_metrics, dict):
        final_test_metrics = None
    development_available = cv_results is not None
    holdout_available = final_test_metrics is not None
    if development_available and holdout_available:
        status = "AVAILABLE"
    elif development_available or holdout_available:
        status = "PARTIAL"
    else:
        status = "UNAVAILABLE"
    selected_model = (
        cv_results.get("selected_model") if cv_results is not None else None
    )
    return {
        "status": status,
        "metadata_source": _display_path(metadata_path),
        "development_cross_validation": cv_results,
        "development_cross_validation_status": (
            "AVAILABLE" if development_available else "UNAVAILABLE"
        ),
        "final_untouched_test": final_test_metrics,
        "final_untouched_test_status": (
            "AVAILABLE" if holdout_available else "UNAVAILABLE"
        ),
        "model_identity": selected_model,
        "saved_decision_threshold": metadata.get(
            "decision_threshold",
            cv_results.get("selected_threshold") if cv_results is not None else None,
        ),
        "features": metadata.get("feature_names", list(FEATURE_NAMES)),
        "target": metadata.get("target", TARGET_NAME),
        "artifact": metadata.get("artifact"),
        "note": (
            None
            if status == "AVAILABLE"
            else (
                "Some saved ML evaluation results are unavailable in the metadata "
                "source. Missing metrics were not recalculated."
            )
        ),
    }


def _render_markdown(results: dict[str, Any]) -> str:
    dataset = results["dataset"]
    ml = results["ml"]
    work_order = results["work_order"]
    end_to_end = results["end_to_end"]
    end_to_end_checks = end_to_end["checks"]
    checks = work_order["checks"]
    return "\n".join(
        [
            "# Offline Evaluation Summary",
            "",
            f"Evaluation dataset: `{dataset['path']}` "
            f"({dataset['case_count']} manually curated cases).",
            "",
            dataset["notes"],
            "",
            "## Executed and pending categories",
            "",
            f"- **ML evaluation:** {ml['status']}. "
            f"Source: `{ml['metadata_source']}`. "
            "No training or metric recomputation was performed.",
            "- **SOP retrieval quality:** NOT EVALUATED. Recall@1/3/5 are "
            "implemented as document-level utilities, but the local mock does "
            "not provide meaningful rankings.",
            "- **Work-order checks:** OFFLINE CONTRACT CHECK EXECUTED against a "
            "deterministic fixture; real LLM quality is NOT EVALUATED.",
            "- **End-to-end behavior:** MOCKED PIPELINE CONTRACT CHECKS EXECUTED "
            f"({len(end_to_end_checks)} scenarios); this is not model-quality "
            "measurement.",
            "",
            "## Work-order fixture checks",
            "",
            f"- Structured output valid: `{checks['structured_output_valid']}`",
            f"- Required fields present: `{checks['required_fields_present']}`",
            f"- Draft remains unapproved: `{checks['remains_unapproved']}`",
            f"- Evidence available: `{checks['evidence_available']}`",
            "- Expected evidence topics: "
            f"`{checks['expected_evidence_topics_represented']}` "
            "(not evaluated without retrieved chunks).",
            f"- Manual content review: {work_order['manual_content_review']}.",
            "",
            "## ML result availability",
            "",
            ml["note"]
            if ml.get("note")
            else (
                "Saved Task 3.2 cross-validation and untouched holdout metrics "
                "are copied from the metadata source above."
            ),
            "",
            "## Service boundary",
            "",
            "Azure AI Search, Azure AI Foundry/LLM, Snowflake, and external "
            "network services were not called. Synthetic SOP relevance judgments "
            "are not industrial ground truth; this report does not establish "
            "real retrieval quality, real LLM quality, or industrial performance.",
            "",
        ]
    )


def _display_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(_PROJECT_ROOT.resolve()).as_posix()
    except ValueError:
        return str(path)


def main() -> None:
    """Run offline checks and write the default reports."""
    results = run_offline_evaluation()
    json_path, markdown_path = write_evaluation_reports(results)
    print(f"Evaluation JSON: {json_path}")
    print(f"Evaluation summary: {markdown_path}")


if __name__ == "__main__":
    main()
