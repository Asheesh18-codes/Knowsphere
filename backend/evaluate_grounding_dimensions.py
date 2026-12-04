import csv
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from groq import Groq

from app.grounding_dimensions import review_dimensions


PROJECT_ROOT = Path(__file__).resolve().parent.parent
CASES_PATH = (
    PROJECT_ROOT / "evaluation" / "grounding_generated_cases.json"
)
OUTPUT_PATH = (
    PROJECT_ROOT / "evaluation" / "grounding_dimensions_results.csv"
)

EXPECTED = {
    "GG-003": ("SUPPORTED", "NEEDS_REVIEW"),
    "GG-015": ("SUPPORTED", "NEEDS_REVIEW"),
    "GG-011": ("SUPPORTED", "NEEDS_REVIEW"),
}


def main():
    load_dotenv(PROJECT_ROOT / "backend" / ".env")

    if not os.environ.get("GROQ_API_KEY"):
        raise SystemExit("GROQ_API_KEY is not set.")

    if OUTPUT_PATH.exists():
        raise SystemExit(
            "Results already exist. Preserve or rename them before rerunning."
        )

    cases = json.loads(CASES_PATH.read_text(encoding="utf-8-sig"))
    by_id = {case["case_id"]: case for case in cases}

    for case_id in EXPECTED:
        if case_id not in by_id:
            raise SystemExit(f"{case_id} not found.")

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

        for case_id, expected in EXPECTED.items():
            case = by_id[case_id]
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
                "case_id": case_id,
                "expected_evidence": expected[0],
                "actual_evidence": actual.get("evidence_support", ""),
                "expected_citations": expected[1],
                "actual_citations": actual.get("citation_association", ""),
                "error_type": error_type,
            }

            writer.writerow(row)
            file.flush()

            print(
                f"{case_id}: "
                f"evidence={row['actual_evidence'] or 'ERROR'}, "
                f"citations={row['actual_citations'] or 'ERROR'}"
            )

    print(f"\nSaved to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()