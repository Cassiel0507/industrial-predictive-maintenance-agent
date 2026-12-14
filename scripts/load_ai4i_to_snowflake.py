"""Validate and append an AI4I CSV to the configured Snowflake RAW table."""

import argparse
import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from industrial_maintenance.config import SnowflakeSettings  # noqa: E402
from industrial_maintenance.services.snowflake import (  # noqa: E402
    load_ai4i_csv_to_snowflake,
)

DEFAULT_INPUT = PROJECT_ROOT / "data" / "raw" / "ai4i2020.csv"


def main() -> None:
    """Load a validated local CSV and report the appended row count."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    arguments = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    settings = SnowflakeSettings.from_environment()
    loaded_rows = load_ai4i_csv_to_snowflake(arguments.input, settings)
    logging.getLogger(__name__).info("Loaded %d rows into Snowflake RAW.", loaded_rows)


if __name__ == "__main__":
    main()
