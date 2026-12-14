"""Deterministic tests for leakage-safe binary model development."""

import math
import sys
from types import ModuleType
from typing import Any

import joblib
import numpy as np
import pandas as pd
import pytest
from sklearn.dummy import DummyClassifier

from industrial_maintenance.ml.dataset import (
    FEATURE_NAMES,
    TARGET_NAME,
    build_feature_matrix,
    class_counts,
)
from industrial_maintenance.ml.training import (
    compute_scale_pos_weight,
    cross_validate_models,
    load_model_artifact,
    run_training_workflow,
    run_training_workflow_from_prepared_features,
    save_model_artifact,
    select_model_by_cross_validation,
)


def _sample_ai4i_data(row_count: int = 100) -> pd.DataFrame:
    failure_labels = [int(index % 5 == 0) for index in range(row_count)]
    return pd.DataFrame(
        {
            "UDI": range(1, row_count + 1),
            "Product ID": [f"L{index:05d}" for index in range(row_count)],
            "Type": ["L", "M", "H"] * (row_count // 3)
            + ["L", "M", "H"][: row_count % 3],
            "Air temperature [K]": [298.0 + index / 100 for index in range(row_count)],
            "Process temperature [K]": [
                308.0 + index / 100 for index in range(row_count)
            ],
            "Rotational speed [rpm]": [
                1400 + index for index in range(row_count)
            ],
            "Torque [Nm]": [40.0 + index / 10 for index in range(row_count)],
            "Tool wear [min]": [index % 250 for index in range(row_count)],
            "Machine failure": failure_labels,
            "TWF": failure_labels,
            "HDF": [0] * row_count,
            "PWF": [0] * row_count,
            "OSF": [0] * row_count,
            "RNF": [0] * row_count,
        }
    )


def test_feature_matrix_excludes_identifiers_and_all_failure_indicators() -> None:
    source_data = _sample_ai4i_data(10)

    features, target = build_feature_matrix(source_data)

    assert tuple(features.columns) == tuple(FEATURE_NAMES)
    excluded_inputs = {
        "UDI",
        "Product ID",
        "Machine failure",
        "TWF",
        "HDF",
        "PWF",
        "OSF",
        "RNF",
    }
    assert not excluded_inputs.intersection(features.columns)
    assert target.tolist() == source_data["Machine failure"].tolist()
    assert features.loc[0, "temperature_difference_k"] == 10.0
    assert math.isclose(
        features.loc[0, "estimated_mechanical_power_w"],
        40.0 * 1400 * 2 * math.pi / 60,
    )


def test_fold_class_weight_uses_only_the_supplied_training_labels() -> None:
    fold_training_target = pd.Series([0] * 6 + [1] * 2)

    assert compute_scale_pos_weight(fold_training_target) == 3.0


def test_xgboost_fold_weights_use_each_fold_training_labels(
    monkeypatch,
) -> None:
    class StubXGBClassifier(DummyClassifier):
        def __init__(self, **parameters: Any) -> None:
            self.parameters = parameters
            super().__init__(strategy="prior")

    xgboost_module = ModuleType("xgboost")
    xgboost_module.XGBClassifier = StubXGBClassifier
    monkeypatch.setitem(sys.modules, "xgboost", xgboost_module)
    features, target = build_feature_matrix(_sample_ai4i_data())

    result = cross_validate_models(features, target, model_names=("xgboost",))[
        "xgboost"
    ]

    assert len(result.xgb_scale_pos_weight_per_fold) == 5
    for fold in result.fold_metrics:
        expected_weight = (
            fold["training_class_counts"]["negative"]
            / fold["training_class_counts"]["positive"]
        )
        assert fold["scale_pos_weight"] == expected_weight


def test_stratified_cv_selects_then_evaluates_untouched_test_once(
    tmp_path,
) -> None:
    source_data = _sample_ai4i_data()

    result = run_training_workflow(
        source_data,
        model_names=("dummy_classifier", "logistic_regression"),
        thresholds=(0.25, 0.5, 0.75),
    )

    assert len(result.split.X_development) == 85
    assert len(result.split.X_test) == 15
    assert set(result.split.X_development.index).isdisjoint(
        result.split.X_test.index
    )
    assert class_counts(result.split.y_development)["positive"] == 17
    assert result.selected_model == select_model_by_cross_validation(
        result.model_results
    )
    for model_result in result.model_results.values():
        assert len(model_result.fold_metrics) == 5
        assert np.isfinite(model_result.out_of_fold_probabilities).all()
        assert set(model_result.mean_metrics) == {
            "precision",
            "recall",
            "f1",
            "average_precision",
            "roc_auc",
            "accuracy",
        }
        assert set(model_result.standard_deviation_metrics) == set(
            model_result.mean_metrics
        )
    assert result.selected_threshold in (0.25, 0.5, 0.75)
    assert sum(map(sum, result.final_test_metrics["confusion_matrix"])) == 15

    artifact_path = tmp_path / "machine_failure_pipeline.joblib"
    save_model_artifact(
        result.final_pipeline,
        artifact_path,
        threshold=result.selected_threshold,
    )
    loaded_artifact = load_model_artifact(artifact_path)
    assert loaded_artifact.threshold == result.selected_threshold
    assert joblib.load(artifact_path)["artifact_version"] == 1
    np.testing.assert_allclose(
        loaded_artifact.predict_proba(result.split.X_test),
        result.final_pipeline.predict_proba(result.split.X_test),
    )
    np.testing.assert_array_equal(
        loaded_artifact.predict(result.split.X_test),
        (
            result.final_pipeline.predict_proba(result.split.X_test)[:, 1]
            >= result.selected_threshold
        ).astype(int),
    )


def test_prepared_feature_workflow_preserves_values_without_rebuilding(
    monkeypatch,
) -> None:
    source_data = _sample_ai4i_data()
    features, target = build_feature_matrix(source_data)
    prepared_data = features.copy()
    prepared_data[TARGET_NAME] = target

    def reject_feature_rebuild(_data: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
        raise AssertionError("Prepared features must not be recalculated.")

    monkeypatch.setattr(
        "industrial_maintenance.ml.training.build_feature_matrix",
        reject_feature_rebuild,
    )
    result = run_training_workflow_from_prepared_features(
        prepared_data,
        model_names=("dummy_classifier", "logistic_regression"),
    )

    split_features = pd.concat(
        [result.split.X_development, result.split.X_test]
    ).sort_index()
    pd.testing.assert_frame_equal(split_features, features)
    assert result.split.y_development.name == TARGET_NAME


def test_prepared_feature_workflow_rejects_wrong_column_order() -> None:
    features, target = build_feature_matrix(_sample_ai4i_data())
    prepared_data = features.copy()
    prepared_data[TARGET_NAME] = target
    wrong_order = prepared_data.loc[
        :, [*reversed(FEATURE_NAMES), TARGET_NAME]
    ]

    with pytest.raises(ValueError, match="exactly match the expected feature order"):
        run_training_workflow_from_prepared_features(wrong_order)


def test_prepared_feature_workflow_requires_target_and_nonempty_data() -> None:
    features, target = build_feature_matrix(_sample_ai4i_data())
    prepared_data = features.copy()
    prepared_data[TARGET_NAME] = target

    with pytest.raises(ValueError, match="expected feature order"):
        run_training_workflow_from_prepared_features(
            prepared_data.drop(columns=TARGET_NAME)
        )
    with pytest.raises(ValueError, match="at least one row"):
        run_training_workflow_from_prepared_features(prepared_data.iloc[0:0])


@pytest.mark.parametrize("invalid_value", [np.nan, np.inf, -np.inf])
def test_prepared_feature_workflow_rejects_non_finite_numeric_features(
    invalid_value: float,
) -> None:
    features, target = build_feature_matrix(_sample_ai4i_data())
    prepared_data = features.copy()
    prepared_data[TARGET_NAME] = target
    prepared_data.loc[0, "temperature_difference_k"] = invalid_value

    with pytest.raises(ValueError, match="numeric features"):
        run_training_workflow_from_prepared_features(prepared_data)


def test_prepared_feature_workflow_rejects_invalid_or_single_class_target() -> None:
    features, target = build_feature_matrix(_sample_ai4i_data())
    prepared_data = features.copy()
    prepared_data[TARGET_NAME] = target
    prepared_data.loc[0, TARGET_NAME] = 2

    with pytest.raises(ValueError, match="binary values"):
        run_training_workflow_from_prepared_features(prepared_data)

    prepared_data[TARGET_NAME] = 0
    with pytest.raises(ValueError, match="both target classes"):
        run_training_workflow_from_prepared_features(prepared_data)
