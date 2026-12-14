"""Train and report the AI4I model using dbt MART features."""

import argparse
import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from train_ai4i_model import _write_results  # noqa: E402

from industrial_maintenance.config import SnowflakeSettings  # noqa: E402
from industrial_maintenance.ml.dataset import FEATURE_NAMES, TARGET_NAME  # noqa: E402
from industrial_maintenance.ml.training import (  # noqa: E402
    MissingOptionalDependencyError,
    run_training_workflow_from_prepared_features,
)
from industrial_maintenance.services.snowflake import (  # noqa: E402
    load_mart_machine_features,
)

DEFAULT_OUTPUT = PROJECT_ROOT / "reports" / "ml" / "snowflake"


def main() -> None:
    """Read dbt MART locally, run the shared workflow, and save separate outputs."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    arguments = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    settings = SnowflakeSettings.from_environment()
    mart_data = load_mart_machine_features(settings)
    prepared_columns = (*FEATURE_NAMES, TARGET_NAME)
    prepared_data = mart_data.loc[:, prepared_columns]
    try:
        result = run_training_workflow_from_prepared_features(prepared_data)
    except MissingOptionalDependencyError as error:
        parser.error(str(error))

    _write_results(
        result,
        mart_data,
        Path("Snowflake MART"),
        arguments.output_dir,
        provenance_note=(
            "MART features were read from Snowflake; model training and evaluation "
            "ran locally."
        ),
    )
    logging.getLogger(__name__).info(
        "Selected %s at threshold %.2f; reports saved to %s",
        result.selected_model,
        result.selected_threshold,
        arguments.output_dir,
    )


if __name__ == "__main__":
    main()
