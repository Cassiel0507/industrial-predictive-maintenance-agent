"""Fold-local model pipelines, stratified cross-validation, and final evaluation."""

from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from types import ModuleType
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from industrial_maintenance.ml.dataset import (
    CATEGORICAL_FEATURES,
    FEATURE_NAMES,
    NUMERIC_FEATURES,
    RANDOM_STATE,
    TARGET_NAME,
    DevelopmentTestSplit,
    build_feature_matrix,
    class_counts,
    stratified_development_test_split,
)
from industrial_maintenance.ml.evaluation import (
    DEFAULT_THRESHOLDS,
    METRIC_NAMES,
    analyze_thresholds,
    evaluate_binary_predictions,
    select_f1_threshold,
)

MODEL_NAMES = (
    "dummy_classifier",
    "logistic_regression",
    "random_forest",
    "xgboost",
)
CV_SPLITS = 5


class MissingOptionalDependencyError(RuntimeError):
    """Explain which optional model dependency must be installed."""


@dataclass
class ModelCrossValidationResult:
    """Per-fold scores, aggregate scores, and out-of-fold development predictions."""

    model_name: str
    fold_metrics: list[dict[str, Any]]
    mean_metrics: dict[str, float]
    standard_deviation_metrics: dict[str, float]
    out_of_fold_probabilities: np.ndarray
    xgb_scale_pos_weight_per_fold: list[float]


@dataclass
class TrainingWorkflowResult:
    """Results from development-only model selection and one final test evaluation."""

    split: DevelopmentTestSplit
    model_results: dict[str, ModelCrossValidationResult]
    comparison: pd.DataFrame
    selected_model: str
    selected_threshold: float
    threshold_analysis: pd.DataFrame
    final_pipeline: Pipeline
    final_test_metrics: dict[str, Any]
    final_xgb_scale_pos_weight: float | None


@dataclass(frozen=True)
class LoadedModelArtifact:
    """Fitted pipeline and its development-selected binary decision threshold."""

    pipeline: Pipeline
    threshold: float

    def predict_proba(self, features: pd.DataFrame) -> np.ndarray:
        """Return class probabilities from the fitted pipeline."""
        return np.asarray(self.pipeline.predict_proba(features), dtype=float)

    def predict(self, features: pd.DataFrame) -> np.ndarray:
        """Predict labels using the threshold selected during model development."""
        probabilities = self.predict_proba(features)
        classes = self.pipeline.named_steps["classifier"].classes_
        positive_class_index = int(np.flatnonzero(classes == 1)[0])
        return (probabilities[:, positive_class_index] >= self.threshold).astype(int)


def compute_scale_pos_weight(training_target: pd.Series) -> float:
    """Compute negatives/positives from only the labels supplied for one fit."""
    if training_target.empty or not training_target.isin((0, 1)).all():
        raise ValueError("Training labels must be a non-empty binary series.")
    counts = training_target.value_counts()
    positive_count = int(counts.get(1, 0))
    negative_count = int(counts.get(0, 0))
    if positive_count == 0 or negative_count == 0:
        raise ValueError("Both classes are required to calculate scale_pos_weight.")
    return negative_count / positive_count


def build_model_pipeline(
    model_name: str, training_target: pd.Series
) -> tuple[Pipeline, float | None]:
    """Build a complete preprocessing/model pipeline for a single training fold."""
    estimator, scale_pos_weight = _build_estimator(model_name, training_target)
    numeric_steps: list[tuple[str, Any]] = [
        ("imputer", SimpleImputer(strategy="median"))
    ]
    if model_name == "logistic_regression":
        numeric_steps.append(("scaler", StandardScaler()))

    categorical_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("one_hot_encoder", OneHotEncoder(handle_unknown="ignore")),
        ]
    )
    preprocessor = ColumnTransformer(
        transformers=[
            ("numeric", Pipeline(steps=numeric_steps), list(NUMERIC_FEATURES)),
            ("categorical", categorical_pipeline, list(CATEGORICAL_FEATURES)),
        ],
        remainder="drop",
        verbose_feature_names_out=False,
    )
    pipeline = Pipeline(
        steps=[
            ("preprocessor", preprocessor),
            ("classifier", estimator),
        ]
    )
    return pipeline, scale_pos_weight


def cross_validate_models(
    features: pd.DataFrame,
    target: pd.Series,
    *,
    model_names: tuple[str, ...] = MODEL_NAMES,
) -> dict[str, ModelCrossValidationResult]:
    """Evaluate every candidate with the required shuffled stratified five folds."""
    _validate_training_data(features, target)
    if not model_names:
        raise ValueError("At least one model must be selected for cross-validation.")
    if len(model_names) != len(set(model_names)):
        raise ValueError("Model names must not contain duplicates.")
    unknown_models = sorted(set(model_names) - set(MODEL_NAMES))
    if unknown_models:
        raise ValueError("Unknown model name(s): " + ", ".join(unknown_models))
    if "xgboost" in model_names:
        _require_xgboost()

    splitter = StratifiedKFold(
        n_splits=CV_SPLITS,
        shuffle=True,
        random_state=RANDOM_STATE,
    )
    results: dict[str, ModelCrossValidationResult] = {}
    for model_name in model_names:
        fold_metrics: list[dict[str, Any]] = []
        scale_pos_weights: list[float] = []
        out_of_fold_probabilities = np.full(len(target), np.nan, dtype=float)

        for fold_number, (train_indices, validation_indices) in enumerate(
            splitter.split(features, target), start=1
        ):
            X_train = features.iloc[train_indices]
            y_train = target.iloc[train_indices]
            X_validation = features.iloc[validation_indices]
            y_validation = target.iloc[validation_indices]

            pipeline, scale_pos_weight = build_model_pipeline(model_name, y_train)
            pipeline.fit(X_train, y_train)
            probabilities = _positive_probabilities(pipeline, X_validation)
            out_of_fold_probabilities[validation_indices] = probabilities
            metrics = evaluate_binary_predictions(
                y_validation, probabilities, threshold=0.5
            )
            fold_metrics.append(
                {
                    "fold": fold_number,
                    "training_rows": len(train_indices),
                    "validation_rows": len(validation_indices),
                    "training_class_counts": class_counts(y_train),
                    "validation_class_counts": class_counts(y_validation),
                    **metrics,
                    "scale_pos_weight": scale_pos_weight,
                }
            )
            if scale_pos_weight is not None:
                scale_pos_weights.append(scale_pos_weight)

        if np.isnan(out_of_fold_probabilities).any():
            raise RuntimeError(
                f"Cross-validation did not produce OOF predictions for {model_name}."
            )
        results[model_name] = ModelCrossValidationResult(
            model_name=model_name,
            fold_metrics=fold_metrics,
            mean_metrics={
                metric: float(
                    np.mean([fold[metric] for fold in fold_metrics])
                )
                for metric in METRIC_NAMES
            },
            standard_deviation_metrics={
                metric: float(
                    np.std([fold[metric] for fold in fold_metrics], ddof=1)
                )
                for metric in METRIC_NAMES
            },
            out_of_fold_probabilities=out_of_fold_probabilities,
            xgb_scale_pos_weight_per_fold=scale_pos_weights,
        )
    return results


def select_model_by_cross_validation(
    results: dict[str, ModelCrossValidationResult],
) -> str:
    """Select by mean Average Precision, then F1 and ROC-AUC as tie-breakers."""
    if not results:
        raise ValueError("At least one cross-validation result is required.")
    return max(
        results,
        key=lambda name: (
            results[name].mean_metrics["average_precision"],
            results[name].mean_metrics["f1"],
            results[name].mean_metrics["roc_auc"],
        ),
    )


def model_comparison_table(
    results: dict[str, ModelCrossValidationResult],
) -> pd.DataFrame:
    """Create mean and fold-standard-deviation columns for all requested metrics."""
    records: list[dict[str, float | str]] = []
    for model_name, result in results.items():
        record: dict[str, float | str] = {"model": model_name}
        for metric in METRIC_NAMES:
            record[f"{metric}_mean"] = result.mean_metrics[metric]
            record[f"{metric}_std"] = result.standard_deviation_metrics[metric]
        records.append(record)
    return pd.DataFrame.from_records(records)


def run_training_workflow(
    data: pd.DataFrame,
    *,
    model_names: tuple[str, ...] = MODEL_NAMES,
    thresholds: tuple[float, ...] = DEFAULT_THRESHOLDS,
) -> TrainingWorkflowResult:
    """Split once, cross-validate development data, select, then test exactly once."""
    features, target = build_feature_matrix(data)
    return _run_training_workflow(features, target, model_names, thresholds)


def run_training_workflow_from_prepared_features(
    data: pd.DataFrame,
    *,
    model_names: tuple[str, ...] = MODEL_NAMES,
    thresholds: tuple[float, ...] = DEFAULT_THRESHOLDS,
) -> TrainingWorkflowResult:
    """Train from ordered, precomputed features without recalculating their values."""
    expected_columns = (*FEATURE_NAMES, TARGET_NAME)
    if tuple(data.columns) != expected_columns:
        raise ValueError(
            "Prepared data columns must exactly match the expected feature order "
            "followed by the target: "
            + ", ".join(expected_columns)
        )
    if data.empty:
        raise ValueError("Prepared training data must contain at least one row.")

    features = data.loc[:, FEATURE_NAMES].copy()
    if features["product_type"].isna().any():
        raise ValueError("Prepared product_type values must not be null.")

    numeric_features = features.loc[:, NUMERIC_FEATURES].apply(
        pd.to_numeric, errors="raise"
    )
    if numeric_features.isna().any().any():
        raise ValueError("Prepared numeric features must not contain null values.")
    if not np.isfinite(numeric_features.to_numpy(dtype=float)).all():
        raise ValueError("Prepared numeric features must contain only finite values.")
    for column in NUMERIC_FEATURES:
        features[column] = numeric_features[column]

    target_values = pd.to_numeric(data[TARGET_NAME], errors="raise")
    if target_values.isna().any() or not target_values.isin((0, 1)).all():
        raise ValueError(
            f"{TARGET_NAME} must contain only non-null binary values 0 or 1."
        )
    target = target_values.astype("int64").rename(TARGET_NAME)
    if target.nunique() != 2:
        raise ValueError("Prepared training data must contain both target classes.")

    return _run_training_workflow(features, target, model_names, thresholds)


def _run_training_workflow(
    features: pd.DataFrame,
    target: pd.Series,
    model_names: tuple[str, ...],
    thresholds: tuple[float, ...],
) -> TrainingWorkflowResult:
    split = stratified_development_test_split(features, target)
    model_results = cross_validate_models(
        split.X_development,
        split.y_development,
        model_names=model_names,
    )
    comparison = model_comparison_table(model_results)
    selected_model = select_model_by_cross_validation(model_results)
    threshold_analysis = analyze_thresholds(
        split.y_development,
        model_results[selected_model].out_of_fold_probabilities,
        thresholds,
    )
    selected_threshold = select_f1_threshold(threshold_analysis)

    final_pipeline, final_scale_pos_weight = build_model_pipeline(
        selected_model, split.y_development
    )
    final_pipeline.fit(split.X_development, split.y_development)
    final_test_probabilities = _positive_probabilities(
        final_pipeline, split.X_test
    )
    final_test_metrics = evaluate_binary_predictions(
        split.y_test,
        final_test_probabilities,
        threshold=selected_threshold,
    )
    return TrainingWorkflowResult(
        split=split,
        model_results=model_results,
        comparison=comparison,
        selected_model=selected_model,
        selected_threshold=selected_threshold,
        threshold_analysis=threshold_analysis,
        final_pipeline=final_pipeline,
        final_test_metrics=final_test_metrics,
        final_xgb_scale_pos_weight=final_scale_pos_weight,
    )


def save_model_artifact(
    pipeline: Pipeline,
    artifact_path: str | Path,
    *,
    threshold: float,
) -> None:
    """Persist the fitted pipeline and its selected binary decision threshold."""
    if not 0.0 <= threshold <= 1.0:
        raise ValueError("The decision threshold must be between 0 and 1.")
    joblib.dump(
        {
            "artifact_version": 1,
            "pipeline": pipeline,
            "threshold": float(threshold),
        },
        artifact_path,
    )


def load_model_artifact(artifact_path: str | Path) -> LoadedModelArtifact:
    """Load a fitted pipeline together with its selected decision threshold."""
    payload = joblib.load(artifact_path)
    if not isinstance(payload, dict) or payload.get("artifact_version") != 1:
        raise ValueError("Unsupported or invalid machine-failure model artifact.")
    pipeline = payload.get("pipeline")
    threshold = payload.get("threshold")
    if not isinstance(pipeline, Pipeline):
        raise TypeError(
            "The saved model artifact does not contain a scikit-learn Pipeline."
        )
    if not isinstance(threshold, (int, float)) or not 0.0 <= threshold <= 1.0:
        raise ValueError("The saved model artifact has an invalid decision threshold.")
    return LoadedModelArtifact(pipeline=pipeline, threshold=float(threshold))


def model_configuration(model_name: str) -> dict[str, Any]:
    """Describe fixed model settings without fitting or loading optional XGBoost."""
    configurations: dict[str, dict[str, Any]] = {
        "dummy_classifier": {"strategy": "most_frequent"},
        "logistic_regression": {
            "class_weight": "balanced",
            "max_iter": 2000,
            "random_state": RANDOM_STATE,
        },
        "random_forest": {
            "n_estimators": 300,
            "min_samples_leaf": 2,
            "class_weight": "balanced_subsample",
            "random_state": RANDOM_STATE,
            "n_jobs": -1,
        },
        "xgboost": {
            "n_estimators": 300,
            "max_depth": 4,
            "learning_rate": 0.05,
            "subsample": 0.9,
            "colsample_bytree": 0.9,
            "reg_lambda": 1.0,
            "objective": "binary:logistic",
            "eval_metric": "logloss",
            "tree_method": "hist",
            "random_state": RANDOM_STATE,
            "n_jobs": 1,
            "scale_pos_weight": "training-fold negatives / positives",
        },
    }
    try:
        return configurations[model_name].copy()
    except KeyError as error:
        raise ValueError(f"Unknown model name: {model_name}") from error


def _build_estimator(
    model_name: str, training_target: pd.Series
) -> tuple[Any, float | None]:
    if model_name == "dummy_classifier":
        return DummyClassifier(strategy="most_frequent"), None
    if model_name == "logistic_regression":
        return (
            LogisticRegression(
                class_weight="balanced",
                max_iter=2000,
                random_state=RANDOM_STATE,
            ),
            None,
        )
    if model_name == "random_forest":
        return (
            RandomForestClassifier(
                n_estimators=300,
                min_samples_leaf=2,
                class_weight="balanced_subsample",
                random_state=RANDOM_STATE,
                n_jobs=-1,
            ),
            None,
        )
    if model_name == "xgboost":
        xgboost = _require_xgboost()
        xgb_classifier = getattr(xgboost, "XGBClassifier")

        scale_pos_weight = compute_scale_pos_weight(training_target)
        return (
            xgb_classifier(
                n_estimators=300,
                max_depth=4,
                learning_rate=0.05,
                subsample=0.9,
                colsample_bytree=0.9,
                reg_lambda=1.0,
                objective="binary:logistic",
                eval_metric="logloss",
                random_state=RANDOM_STATE,
                n_jobs=1,
                tree_method="hist",
                scale_pos_weight=scale_pos_weight,
            ),
            scale_pos_weight,
        )
    raise ValueError(f"Unknown model name: {model_name}")


def _require_xgboost() -> ModuleType:
    try:
        return import_module("xgboost")
    except ModuleNotFoundError as error:
        if error.name != "xgboost":
            raise
        raise MissingOptionalDependencyError(
            "XGBoost is required to compare all requested models. Install it with "
            '`python -m pip install -e ".[ml,analysis]"`.'
        ) from error


def _positive_probabilities(
    pipeline: Pipeline, features: pd.DataFrame
) -> np.ndarray:
    probabilities = pipeline.predict_proba(features)
    classifier_classes = pipeline.named_steps["classifier"].classes_
    positive_class_index = int(np.flatnonzero(classifier_classes == 1)[0])
    return np.asarray(probabilities[:, positive_class_index], dtype=float)


def _validate_training_data(features: pd.DataFrame, target: pd.Series) -> None:
    if tuple(features.columns) != tuple(FEATURE_NAMES):
        raise ValueError(
            "Feature columns must match the documented order: "
            + ", ".join(FEATURE_NAMES)
        )
    if len(features) != len(target) or not features.index.equals(target.index):
        raise ValueError("Features and target must have matching rows and indexes.")
    if not target.isin((0, 1)).all():
        raise ValueError("Target must contain only binary values 0 or 1.")
    if target.nunique() != 2:
        raise ValueError("Training data must contain both target classes.")
    if int(target.value_counts().min()) < CV_SPLITS:
        raise ValueError(
            f"At least {CV_SPLITS} observations per class are needed for "
            "stratified five-fold CV."
        )
