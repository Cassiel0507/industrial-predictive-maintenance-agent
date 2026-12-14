"""Binary classification metrics and development-only threshold analysis."""

from collections.abc import Sequence
from typing import TypedDict

import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)

METRIC_NAMES = (
    "precision",
    "recall",
    "f1",
    "average_precision",
    "roc_auc",
    "accuracy",
)
DEFAULT_THRESHOLDS = tuple(round(value, 2) for value in np.arange(0.05, 1.0, 0.05))


class BinaryMetrics(TypedDict):
    """Scores and fixed-label confusion matrix for a binary classifier."""

    precision: float
    recall: float
    f1: float
    average_precision: float
    roc_auc: float
    accuracy: float
    confusion_matrix: list[list[int]]


def evaluate_binary_predictions(
    y_true: pd.Series | np.ndarray,
    positive_probabilities: Sequence[float] | np.ndarray,
    *,
    threshold: float = 0.5,
) -> BinaryMetrics:
    """Calculate positive-class, ranking, accuracy, and confusion metrics."""
    true_values = np.asarray(y_true, dtype=int)
    probabilities = np.asarray(positive_probabilities, dtype=float)
    _validate_predictions(true_values, probabilities, threshold)
    predicted_values = (probabilities >= threshold).astype(int)
    matrix = confusion_matrix(true_values, predicted_values, labels=[0, 1])
    return {
        "precision": float(
            precision_score(true_values, predicted_values, zero_division=0)
        ),
        "recall": float(recall_score(true_values, predicted_values, zero_division=0)),
        "f1": float(f1_score(true_values, predicted_values, zero_division=0)),
        "average_precision": float(
            average_precision_score(true_values, probabilities)
        ),
        "roc_auc": float(roc_auc_score(true_values, probabilities)),
        "accuracy": float(accuracy_score(true_values, predicted_values)),
        "confusion_matrix": matrix.astype(int).tolist(),
    }


def analyze_thresholds(
    y_true: pd.Series | np.ndarray,
    positive_probabilities: Sequence[float] | np.ndarray,
    thresholds: Sequence[float] = DEFAULT_THRESHOLDS,
) -> pd.DataFrame:
    """Measure false-positive/false-negative trade-offs at fixed thresholds."""
    true_values = np.asarray(y_true, dtype=int)
    probabilities = np.asarray(positive_probabilities, dtype=float)
    records: list[dict[str, float | int]] = []
    for threshold in thresholds:
        metrics = evaluate_binary_predictions(
            true_values, probabilities, threshold=float(threshold)
        )
        true_negative, false_positive = metrics["confusion_matrix"][0]
        false_negative, true_positive = metrics["confusion_matrix"][1]
        records.append(
            {
                "threshold": float(threshold),
                "precision": float(metrics["precision"]),
                "recall": float(metrics["recall"]),
                "f1": float(metrics["f1"]),
                "accuracy": float(metrics["accuracy"]),
                "true_negative": true_negative,
                "false_positive": false_positive,
                "false_negative": false_negative,
                "true_positive": true_positive,
            }
        )
    return pd.DataFrame.from_records(records)


def select_f1_threshold(threshold_results: pd.DataFrame) -> float:
    """Select a development threshold by F1, then precision, then higher threshold.

    This is a validation-only candidate threshold, not a production decision rule.
    """
    required_columns = {"threshold", "f1", "precision"}
    missing_columns = required_columns - set(threshold_results.columns)
    if missing_columns:
        raise ValueError(
            "Threshold results are missing: " + ", ".join(sorted(missing_columns))
        )
    if threshold_results.empty:
        raise ValueError("Threshold results must contain at least one threshold.")
    best = threshold_results.sort_values(
        ["f1", "precision", "threshold"],
        ascending=[False, False, False],
        kind="stable",
    ).iloc[0]
    return float(best["threshold"])


def _validate_predictions(
    y_true: np.ndarray, probabilities: np.ndarray, threshold: float
) -> None:
    if y_true.ndim != 1 or probabilities.ndim != 1:
        raise ValueError("Targets and probabilities must be one-dimensional.")
    if len(y_true) == 0 or len(y_true) != len(probabilities):
        raise ValueError("Targets and probabilities must have equal, non-zero lengths.")
    if not np.isin(y_true, (0, 1)).all():
        raise ValueError("Targets must contain only binary values 0 or 1.")
    if not np.isfinite(probabilities).all():
        raise ValueError("Predicted probabilities must all be finite.")
    if ((probabilities < 0) | (probabilities > 1)).any():
        raise ValueError("Predicted probabilities must be between 0 and 1.")
    if not 0 <= threshold <= 1:
        raise ValueError("Decision threshold must be between 0 and 1.")
    if np.unique(y_true).size != 2:
        raise ValueError("ROC-AUC requires both binary classes in the evaluation set.")
