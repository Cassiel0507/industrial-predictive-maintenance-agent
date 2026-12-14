"""Train, compare, and report AI4I binary machine-failure models offline."""

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from industrial_maintenance.data.ingestion import (  # noqa: E402
    validate_ai4i_dataframe,
)
from industrial_maintenance.ml.dataset import class_counts  # noqa: E402
from industrial_maintenance.ml.training import (  # noqa: E402
    MissingOptionalDependencyError,
    TrainingWorkflowResult,
    model_configuration,
    run_training_workflow,
    save_model_artifact,
)

logger = logging.getLogger(__name__)
DEFAULT_INPUT = PROJECT_ROOT / "data" / "raw" / "ai4i2020.csv"
DEFAULT_OUTPUT = PROJECT_ROOT / "reports" / "ml"


def main() -> None:
    """Run the local AI4I experiment and write its model and reports."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    arguments = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if not arguments.input.is_file():
        parser.error(
            f"AI4I CSV not found at {arguments.input}. Download it with "
            "`python scripts\\download_ai4i_dataset.py`."
        )

    source_data = pd.read_csv(
        arguments.input,
        dtype={"Product ID": "string", "Type": "string"},
    )
    validate_ai4i_dataframe(source_data)
    try:
        result = run_training_workflow(source_data)
    except MissingOptionalDependencyError as error:
        parser.error(str(error))
    _write_results(result, source_data, arguments.input, arguments.output_dir)
    logger.info(
        "Selected %s at threshold %.2f; reports saved to %s",
        result.selected_model,
        result.selected_threshold,
        arguments.output_dir,
    )


def _write_results(
    result: TrainingWorkflowResult,
    source_data: pd.DataFrame,
    input_path: Path,
    output_directory: Path,
    *,
    provenance_note: str = (
        "Generated from the local dataset only; no external API or cloud service "
        "was used."
    ),
) -> None:
    output_directory.mkdir(parents=True, exist_ok=True)
    model_path = output_directory / "machine_failure_pipeline.joblib"
    save_model_artifact(
        result.final_pipeline,
        model_path,
        threshold=result.selected_threshold,
    )

    result.comparison.to_csv(output_directory / "cv_model_comparison.csv", index=False)
    _fold_metrics_frame(result).to_csv(
        output_directory / "cv_fold_metrics.csv", index=False
    )
    result.threshold_analysis.to_csv(
        output_directory / "development_threshold_analysis.csv", index=False
    )

    metadata = _metadata(result, source_data, input_path, model_path)
    with (output_directory / "model_metadata.json").open(
        "w", encoding="utf-8"
    ) as metadata_file:
        json.dump(
            metadata,
            metadata_file,
            indent=2,
            allow_nan=False,
            default=_json_default,
        )
        metadata_file.write("\n")

    generated_charts = _save_charts(result, output_directory / "charts")
    report = _markdown_report(
        result,
        source_data,
        input_path,
        generated_charts,
        provenance_note=provenance_note,
    )
    (output_directory / "model_evaluation.md").write_text(
        report + "\n", encoding="utf-8"
    )


def _metadata(
    result: TrainingWorkflowResult,
    source_data: pd.DataFrame,
    input_path: Path,
    model_path: Path,
) -> dict[str, Any]:
    return {
        "target": "Machine failure",
        "input_dataset": input_path.name,
        "dataset_rows": len(source_data),
        "development_class_counts": class_counts(result.split.y_development),
        "test_class_counts": class_counts(result.split.y_test),
        "test_fraction": len(result.split.y_test) / len(source_data),
        "random_state": 42,
        "cv": {
            "strategy": "StratifiedKFold",
            "n_splits": 5,
            "shuffle": True,
            "random_state": 42,
            "models": {
                name: {
                    "configuration": model_configuration(name),
                    "mean_metrics": model_result.mean_metrics,
                    "standard_deviation_metrics": (
                        model_result.standard_deviation_metrics
                    ),
                    "fold_metrics": model_result.fold_metrics,
                    "xgb_scale_pos_weight_per_fold": (
                        model_result.xgb_scale_pos_weight_per_fold
                    ),
                }
                for name, model_result in result.model_results.items()
            },
            "selection_metric": "mean average_precision",
            "selected_model": result.selected_model,
            "selected_threshold": result.selected_threshold,
        },
        "final_test_metrics": result.final_test_metrics,
        "final_xgb_scale_pos_weight": result.final_xgb_scale_pos_weight,
        "artifact": model_path.name,
        "decision_threshold": result.selected_threshold,
        "feature_names": list(result.split.X_development.columns),
    }


def _fold_metrics_frame(result: TrainingWorkflowResult) -> pd.DataFrame:
    records: list[dict[str, Any]] = []
    for model_name, model_result in result.model_results.items():
        for fold in model_result.fold_metrics:
            true_negative, false_positive = fold["confusion_matrix"][0]
            false_negative, true_positive = fold["confusion_matrix"][1]
            records.append(
                {
                    "model": model_name,
                    "fold": fold["fold"],
                    "training_rows": fold["training_rows"],
                    "validation_rows": fold["validation_rows"],
                    "training_class_counts": json.dumps(
                        fold["training_class_counts"], sort_keys=True
                    ),
                    "validation_class_counts": json.dumps(
                        fold["validation_class_counts"], sort_keys=True
                    ),
                    "true_negative": true_negative,
                    "false_positive": false_positive,
                    "false_negative": false_negative,
                    "true_positive": true_positive,
                    **{
                        metric: fold[metric]
                        for metric in (
                            "precision",
                            "recall",
                            "f1",
                            "average_precision",
                            "roc_auc",
                            "accuracy",
                        )
                    },
                    "scale_pos_weight": fold["scale_pos_weight"],
                }
            )
    return pd.DataFrame.from_records(records)


def _markdown_report(
    result: TrainingWorkflowResult,
    source_data: pd.DataFrame,
    input_path: Path,
    generated_charts: list[str],
    *,
    provenance_note: str = (
        "Generated from the local dataset only; no external API or cloud service "
        "was used."
    ),
) -> str:
    fold_table = _markdown_table(_fold_metrics_frame(result))
    comparison_table = _markdown_table(result.comparison)
    test_metrics = result.final_test_metrics
    test_matrix = test_metrics["confusion_matrix"]
    return f"""# AI4I machine-failure model evaluation

## Dataset and split

- Input: `{input_path.name}` ({len(source_data):,} observations).
- Target: original binary `Machine failure`; failure-mode labels were not reconciled
  with it.
- Inputs: product type, five original point-wise sensors, temperature difference,
  and estimated mechanical power. UDI, Product ID, target labels, and failure
  indicators are not model inputs. No row order or historical window features are
  used.
- Stratified split: {len(result.split.X_development):,} development rows
  ({len(result.split.X_development) / len(source_data):.1%}) and
  {len(result.split.X_test):,} untouched test rows
  ({len(result.split.X_test) / len(source_data):.1%}); random state 42.
- Development class counts: `{class_counts(result.split.y_development)}`.
- Untouched test class counts: `{class_counts(result.split.y_test)}`.

## Cross-validation model comparison

Five-fold `StratifiedKFold(shuffle=True, random_state=42)` was run only on the
development set. Each fold fits imputation, encoding, scaling (for logistic
regression), and the classifier inside one pipeline. XGBoost class imbalance is
computed from that fold's training labels only. Values below are fold means and
sample standard deviations; Average Precision is the primary ranking metric.

{comparison_table}

### Individual validation folds

{fold_table}

## Model selection and threshold

Selected **{result.selected_model}** by highest mean cross-validation Average
Precision. Ties are resolved by mean F1, then mean ROC-AUC, then candidate order.
The decision threshold **{result.selected_threshold:.2f}** was selected by F1,
then precision, then higher threshold using only the selected model's out-of-fold
development probabilities. It was not tuned on the test data.

## Final untouched test-set results

After selection, the selected pipeline was refit on all development rows and
evaluated once on the untouched test set at threshold {result.selected_threshold:.2f}.

{_markdown_table(pd.DataFrame([{
    metric: test_metrics[metric]
    for metric in (
        "precision",
        "recall",
        "f1",
        "average_precision",
        "roc_auc",
        "accuracy",
    )
}]))}

Confusion matrix (rows: actual 0/1; columns: predicted 0/1):

```text
{test_matrix[0]}
{test_matrix[1]}
```

The test metrics are separate from cross-validation and were not used for model or
threshold selection. The fitted preprocessing-and-model pipeline is saved as
`machine_failure_pipeline.joblib`; its settings and metrics are in
`model_metadata.json`.

## Charts

{chr(10).join(f"- `{chart}`" for chart in generated_charts)}

{provenance_note}
"""


def _markdown_table(data: pd.DataFrame) -> str:
    if data.empty:
        return "_No results._"
    columns = [str(column) for column in data.columns]
    rows = [
        ["—" if pd.isna(value) else str(value) for value in row]
        for row in data.itertuples(index=False, name=None)
    ]
    lines = [
        "| " + " | ".join(columns) + " |",
        "| " + " | ".join("---" for _ in columns) + " |",
    ]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    return "\n".join(lines)


def _save_charts(result: TrainingWorkflowResult, chart_directory: Path) -> list[str]:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError as error:
        raise RuntimeError(
            "Chart generation requires optional analysis dependencies. Install with "
            '`python -m pip install -e ".[ml,analysis]"`.'
        ) from error

    chart_directory.mkdir(parents=True, exist_ok=True)
    generated: list[str] = []
    plt.style.use("ggplot")

    comparison = result.comparison
    figure, axis = plt.subplots(figsize=(9, 5))
    axis.bar(
        comparison["model"],
        comparison["average_precision_mean"],
        yerr=comparison["average_precision_std"],
        capsize=4,
    )
    axis.set_ylabel("Average Precision (PR-AUC)")
    axis.set_title("Development 5-Fold Cross-Validation")
    axis.tick_params(axis="x", labelrotation=20)
    figure.tight_layout()
    _save_figure(figure, chart_directory / "cross_validation_pr_auc.png")
    generated.append("charts/cross_validation_pr_auc.png")

    figure, axis = plt.subplots(figsize=(8, 5))
    for metric in ("precision", "recall", "f1"):
        axis.plot(
            result.threshold_analysis["threshold"],
            result.threshold_analysis[metric],
            marker="o",
            label=metric.title(),
        )
    axis.axvline(
        result.selected_threshold,
        color="black",
        linestyle="--",
        label=f"Selected {result.selected_threshold:.2f}",
    )
    axis.set_xlabel("Decision threshold")
    axis.set_ylabel("Out-of-fold development score")
    axis.set_title("Threshold Selection on Development OOF Predictions")
    axis.legend()
    figure.tight_layout()
    _save_figure(figure, chart_directory / "development_threshold_analysis.png")
    generated.append("charts/development_threshold_analysis.png")

    confusion = np.asarray(result.final_test_metrics["confusion_matrix"])
    figure, axis = plt.subplots(figsize=(5, 4))
    image = axis.imshow(confusion, cmap="Blues")
    axis.set_xticks((0, 1), ("Predicted 0", "Predicted 1"))
    axis.set_yticks((0, 1), ("Actual 0", "Actual 1"))
    axis.set_title("Untouched Test-Set Confusion Matrix")
    for row in range(2):
        for column in range(2):
            axis.text(
                column,
                row,
                str(confusion[row, column]),
                ha="center",
                va="center",
            )
    figure.colorbar(image, ax=axis, label="Observations")
    figure.tight_layout()
    _save_figure(figure, chart_directory / "final_test_confusion_matrix.png")
    generated.append("charts/final_test_confusion_matrix.png")
    return generated


def _save_figure(figure: Any, path: Path) -> None:
    import matplotlib.pyplot as plt

    figure.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(figure)


def _json_default(value: Any) -> Any:
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable.")


if __name__ == "__main__":
    main()
