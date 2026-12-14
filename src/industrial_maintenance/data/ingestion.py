"""AI4I CSV loading, column mapping, and offline data validation."""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

AI4I_COLUMN_MAPPING = {
    "UDI": "udi",
    "Product ID": "product_id",
    "Type": "product_type",
    "Air temperature [K]": "air_temperature_k",
    "Process temperature [K]": "process_temperature_k",
    "Rotational speed [rpm]": "rotational_speed_rpm",
    "Torque [Nm]": "torque_nm",
    "Tool wear [min]": "tool_wear_min",
    "Machine failure": "machine_failure",
    "TWF": "twf",
    "HDF": "hdf",
    "PWF": "pwf",
    "OSF": "osf",
    "RNF": "rnf",
}

_NUMERIC_COLUMNS = {
    source_name: canonical_name
    for source_name, canonical_name in AI4I_COLUMN_MAPPING.items()
    if source_name not in {"Product ID", "Type"}
}
_FAILURE_COLUMNS = (
    "Machine failure",
    "TWF",
    "HDF",
    "PWF",
    "OSF",
    "RNF",
)
_PRODUCT_TYPES = {"H", "L", "M"}


class DataValidationError(ValueError):
    """Report all detected AI4I input validation issues without dropping rows."""

    def __init__(self, row_count: int, issues: list[str]) -> None:
        self.row_count = row_count
        self.issues = tuple(issues)
        details = "\n - ".join(issues)
        super().__init__(f"AI4I validation failed for {row_count} rows:\n - {details}")


def load_ai4i_csv(csv_path: str | Path) -> pd.DataFrame:
    """Read, map, and validate an AI4I CSV file without external services."""
    source_data = pd.read_csv(
        csv_path,
        dtype={"Product ID": "string", "Type": "string"},
    )
    validated_data = validate_ai4i_dataframe(source_data)
    logger.info("Validated %d AI4I sensor rows from %s", len(validated_data), csv_path)
    return validated_data


def validate_ai4i_dataframe(source_data: pd.DataFrame) -> pd.DataFrame:
    """Map all expected source columns and reject invalid or unrecognized data."""
    row_count = len(source_data)
    if row_count == 0:
        raise DataValidationError(0, ["Dataset contains no data rows."])
    source_columns = list(source_data.columns)
    duplicate_columns = source_data.columns[source_data.columns.duplicated()].tolist()
    if duplicate_columns:
        raise DataValidationError(
            row_count, [f"Duplicate CSV columns: {', '.join(duplicate_columns)}"]
        )

    expected_columns = set(AI4I_COLUMN_MAPPING)
    missing_columns = sorted(expected_columns - set(source_columns))
    unexpected_columns = sorted(set(source_columns) - expected_columns)
    schema_issues: list[str] = []
    if missing_columns:
        schema_issues.append(f"Missing required columns: {', '.join(missing_columns)}")
    if unexpected_columns:
        schema_issues.append(
            "Unrecognized columns (not discarded): " + ", ".join(unexpected_columns)
        )
    if schema_issues:
        raise DataValidationError(row_count, schema_issues)

    canonical_data: dict[str, pd.Series] = {}
    issues: list[str] = []

    product_ids = source_data["Product ID"].astype("string").str.strip()
    missing_product_ids = product_ids.isna() | product_ids.eq("")
    if missing_product_ids.any():
        issues.append(
            "product_id is required; "
            f"missing at CSV row(s): {_row_numbers(missing_product_ids)}"
        )
    canonical_data["product_id"] = product_ids

    product_types = source_data["Type"].astype("string").str.strip()
    missing_product_types = product_types.isna() | product_types.eq("")
    invalid_product_types = product_types.notna() & ~product_types.isin(_PRODUCT_TYPES)
    if missing_product_types.any():
        issues.append(
            "product_type is required; "
            f"missing at CSV row(s): {_row_numbers(missing_product_types)}"
        )
    if invalid_product_types.any():
        issues.append(
            "product_type must be one of H, L, M; invalid at CSV row(s): "
            f"{_row_numbers(invalid_product_types)}"
        )
    canonical_data["product_type"] = product_types

    numeric_data: dict[str, pd.Series] = {}
    for source_name, canonical_name in _NUMERIC_COLUMNS.items():
        original_values = source_data[source_name]
        numeric_values = pd.to_numeric(original_values, errors="coerce")
        invalid_numeric = original_values.notna() & numeric_values.isna()
        if invalid_numeric.any():
            issues.append(
                f"{canonical_name} contains non-numeric values at CSV row(s): "
                f"{_row_numbers(invalid_numeric)}"
            )

        missing_numeric = original_values.isna()
        if missing_numeric.any():
            issues.append(
                f"{canonical_name} is required; "
                f"missing at CSV row(s): {_row_numbers(missing_numeric)}"
            )

        finite_values = np.isfinite(
            numeric_values.to_numpy(dtype=float, na_value=np.nan)
        )
        non_finite = (
            pd.Series(~finite_values, index=source_data.index) & ~missing_numeric
        )
        if non_finite.any():
            issues.append(
                f"{canonical_name} must be finite at CSV row(s): "
                f"{_row_numbers(non_finite)}"
            )

        numeric_data[source_name] = numeric_values
        canonical_data[canonical_name] = numeric_values

    udi_values = numeric_data["UDI"]
    invalid_udi = udi_values.notna() & (
        (udi_values % 1 != 0) | (udi_values <= 0)
    )
    if invalid_udi.any():
        issues.append(
            "udi must be a positive integer at CSV row(s): "
            f"{_row_numbers(invalid_udi)}"
        )
    duplicate_udi = udi_values.notna() & udi_values.duplicated(keep=False)
    if duplicate_udi.any():
        issues.append(
            "udi values must be unique within the input; duplicates at CSV row(s): "
            f"{_row_numbers(duplicate_udi)}"
        )

    for source_name in _FAILURE_COLUMNS:
        label_values = numeric_data[source_name]
        invalid_labels = label_values.notna() & ~label_values.isin({0, 1})
        if invalid_labels.any():
            issues.append(
                f"{AI4I_COLUMN_MAPPING[source_name]} must be binary (0 or 1) at "
                f"CSV row(s): {_row_numbers(invalid_labels)}"
            )

    if issues:
        raise DataValidationError(row_count, issues)

    validated_data = pd.DataFrame(canonical_data, index=source_data.index)
    validated_data["udi"] = validated_data["udi"].astype("int64")
    for source_name in _FAILURE_COLUMNS:
        validated_data[AI4I_COLUMN_MAPPING[source_name]] = validated_data[
            AI4I_COLUMN_MAPPING[source_name]
        ].astype("int64")
    ordered_columns = list(AI4I_COLUMN_MAPPING.values())
    return validated_data.loc[:, ordered_columns].reset_index(drop=True)


def _row_numbers(mask: pd.Series, limit: int = 10) -> str:
    """Format one-based data row locations, including the CSV header line."""
    rows = (mask.to_numpy().nonzero()[0] + 2).tolist()
    formatted_rows = ", ".join(str(row) for row in rows[:limit])
    if len(rows) > limit:
        formatted_rows += f", and {len(rows) - limit} more"
    return formatted_rows
