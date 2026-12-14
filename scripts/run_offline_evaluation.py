"""Run the offline evaluation framework from a source checkout."""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))
    from industrial_maintenance.evaluation.runner import main as run_evaluation

    run_evaluation()

if __name__ == "__main__":
    main()
