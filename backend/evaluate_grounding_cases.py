import csv
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from groq import Groq

from app.grounding_service import review_grounding


PROJECT_ROOT = Path(__file__).resolve().parent.parent
CASES_PATH = PROJECT_ROOT / "evaluation" / "grounding_fixed_cases.json"
RESULTS_PATH = PROJECT_ROOT / "evaluation" / "grounding_fixed_results.csv"


def main():
    load_dotenv(PROJECT_ROOT / "backend" / ".env")

    if not os.environ.get("GROQ_API_KEY"):
        raise SystemExit("GROQ_API_KEY is not set.")

    if RESULTS_PATH.exists():
        raise SystemExit(
            f"Results already exist at {RESULTS_PATH}. "
            "Rename them before another run."
        )

    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))

    if not isinstance(cases, list) or not cases:
        raise SystemExit("The cases file must contain a non-empty list.")

    ids = [case["case_id"] for case in cases]
    if len(ids) != len(set(ids)):
        raise SystemExit("Case IDs must be unique.")

    client = Groq()
    results = []

    for case in cases:
        verdict = ""
        error_type = ""

        try:
            verdict = review_grounding(
                client,
                case["answer"],
                case["sources"],
            )
        except Exception as error:
            error_type = type(error).__name__

        expected = case["expected"]

        results.append(
            {
                "case_id": case["case_id"],
                "expected": expected,
                "actual": verdict,
                "match": (
                    "yes" if verdict == expected
                    else "no" if verdict
                    else "not evaluated"
                ),
                "error_type": error_type,
                "notes": "",
            }
        )

        print(
            f"{case['case_id']}: expected={expected}, "
            f"actual={verdict or 'ERROR'}"
        )

    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)

    with RESULTS_PATH.open("x", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=results[0].keys())
        writer.writeheader()
        writer.writerows(results)

    print(f"\nSaved {len(results)} rows to {RESULTS_PATH}")


if __name__ == "__main__":
    main()