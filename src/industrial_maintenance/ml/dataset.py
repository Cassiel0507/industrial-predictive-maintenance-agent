"""Leakage-safe feature construction and stratified development/test split."""

import math
from dataclasses import dataclass

import pandas as pd
from sklearn.model_selection import train_test_split

TARGET_NAME = "Machine failure"
RANDOM_STATE = 42
TEST_SIZE = 0.15

NUMERIC_FEATURES = (
    "air_temperature_k",
    "process_temperature_k",
    "rotational_speed_rpm",
    "torque_nm",
    "tool_wear_min",
    "temperature_difference_k",
    "estimated_mechanical_power_w",
)
CATEGORICAL_FEATURES = ("product_type",)
FEATURE_NAMES = (*CATEGORICAL_FEATURES, *NUMERIC_FEATURES)
SOURCE_FEATURE_COLUMNS = (
    "Type",
    "Air temperature [K]",
    "Process temperature [K]",
    "Rotational speed [rpm]",
    "Torque [Nm]",
    "Tool wear [min]",
    TARGET_NAME,
)
FAILURE_MODE_COLUMNS = ("TWF", "HDF", "PWF", "OSF", "RNF")


@dataclass(frozen=True)
class DevelopmentTestSplit:
    """Stratified 85% development and untouched 15% test observations."""

    X_development: pd.DataFrame
    X_test: pd.DataFrame
    y_development: pd.Series
    y_test: pd.Series


def build_feature_matrix(data: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """Build permitted point-wise inputs and extract the original binary target.

    UDI, Product ID, Machine failure, and all failure-mode labels are excluded
    from X. Machine failure values are copied unchanged into y.
    """
    missing_columns = [
        column for column in SOURCE_FEATURE_COLUMNS if column not in data.columns
    ]
    if missing_columns:
        raise ValueError("Missing required AI4I columns: " + ", ".join(missing_columns))

    air_temperature = pd.to_numeric(data["Air temperature [K]"], errors="raise")
    process_temperature = pd.to_numeric(
        data["Process temperature [K]"], errors="raise"
    )
    rotational_speed = pd.to_numeric(data["Rotational speed [rpm]"], errors="raise")
    torque = pd.to_numeric(data["Torque [Nm]"], errors="raise")
    tool_wear = pd.to_numeric(data["Tool wear [min]"], errors="raise")

    features = pd.DataFrame(
        {
            "product_type": data["Type"].astype("object"),
            "air_temperature_k": air_temperature,
            "process_temperature_k": process_temperature,
            "rotational_speed_rpm": rotational_speed,
            "torque_nm": torque,
            "tool_wear_min": tool_wear,
            "temperature_difference_k": process_temperature - air_temperature,
            "estimated_mechanical_power_w": torque
            * rotational_speed
            * 2
            * math.pi
            / 60,
        },
        index=data.index,
    ).loc[:, FEATURE_NAMES]

    target_values = pd.to_numeric(data[TARGET_NAME], errors="raise")
    if target_values.isna().any() or not target_values.isin((0, 1)).all():
        raise ValueError(
            "Machine failure must contain only non-null binary values 0 or 1."
        )
    target = target_values.astype("int64").rename(TARGET_NAME)
    return features, target


def stratified_development_test_split(
    features: pd.DataFrame,
    target: pd.Series,
    *,
    test_size: float = TEST_SIZE,
    random_state: int = RANDOM_STATE,
) -> DevelopmentTestSplit:
    """Reserve a stratified test set before any model selection or preprocessing."""
    if len(features) != len(target):
        raise ValueError("Features and target must contain the same number of rows.")
    if not target.isin((0, 1)).all():
        raise ValueError("Target must contain only binary values 0 or 1.")
    X_development, X_test, y_development, y_test = train_test_split(
        features,
        target,
        test_size=test_size,
        random_state=random_state,
        stratify=target,
    )
    return DevelopmentTestSplit(
        X_development=X_development,
        X_test=X_test,
        y_development=y_development,
        y_test=y_test,
    )


def class_counts(target: pd.Series) -> dict[str, int]:
    """Return stable negative/positive counts for a binary target."""
    return {
        "negative": int(target.eq(0).sum()),
        "positive": int(target.eq(1).sum()),
        "total": int(len(target)),
    }
