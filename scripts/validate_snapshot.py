from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Ensure the repository root is importable when this file is run by path.
REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT))

from src.snapshot_validation import validate_snapshot_files


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate the committed ClinicalTrials.gov output snapshot.")
    parser.add_argument("--output-dir", default="output", help="Directory containing the exported CSV and JSON files.")
    args = parser.parse_args()

    result = validate_snapshot_files(Path(args.output_dir))
    print(f"Snapshot validation passed: {result['checks_passed']} checks.")
    print(f"Manual-review candidates: {result['manual_review_candidates']}")
    print(f"Report: {result['report_path']}")


if __name__ == "__main__":
    main()
