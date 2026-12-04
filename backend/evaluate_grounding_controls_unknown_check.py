import csv
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from groq import Groq

from app.grounding_dimensions import review_dimensions


PROJECT_ROOT = Path(__file__).resolve().parent.parent
CASES_PATH = (
    PROJECT_ROOT / "evaluation" / "grounding_dimension_controls.json"
)
OUTPUT_PATH = (
    PROJECT_ROOT
    / "evaluation"
    / "grounding_controls_unknown_check_results.csv"
)


def main():
    load_dotenv(PROJECT_ROOT / "backend" / ".env")

    if not os.environ.get("GROQ_API_KEY"):
        raise SystemExit("GROQ_API_KEY is not set.")

    if OUTPUT_PATH.exists():
        raise SystemExit(
            "Results already exist. Preserve or rename them before rerunning."
        )

    cases = json.loads(CASES_PATH.read_text(encoding="utf-8-sig"))

    if not isinstance(cases, list) or not cases:
        raise SystemExit("The control file must contain a non-empty list.")

    ids = [case["case_id"] for case in cases]
    if len(ids) != len(set(ids)):
        raise SystemExit("Control case IDs must be unique.")

    client = Groq()

    fields = [
        "case_id",
        "expected_evidence",
        "actual_evidence",
        "expected_citations",
        "actual_citations",
        "error_type",
    ]

    with OUTPUT_PATH.open("x", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        file.flush()

        for case in cases:
            actual = {}
            error_type = ""

            try:
                actual = review_dimensions(
                    client,
                    case["answer"],
                    case["sources"],
                )
            except Exception as error:
                error_type = type(error).__name__

            row = {
                "case_id": case["case_id"],
                "expected_evidence": case["expected_evidence"],
                "actual_evidence": actual.get("evidence_support", ""),
                "expected_citations": case["expected_citations"],
                "actual_citations": actual.get("citation_association", ""),
                "error_type": error_type,
            }

            writer.writerow(row)
            file.flush()

            print(
                f"{case['case_id']}: "
                f"evidence={row['actual_evidence'] or 'ERROR'}, "
                f"citations={row['actual_citations'] or 'ERROR'}"
            )

    print(f"\nSaved to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()