import csv
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from groq import Groq

from app.grounding_service import review_grounding


PROJECT_ROOT = Path(__file__).resolve().parent.parent
CASES_PATH = PROJECT_ROOT / "evaluation" / "citation_intro_cases.json"
RESULTS_PATH = (
    PROJECT_ROOT / "evaluation" / "citation_intro_results_revised.csv"
)


def main():
    load_dotenv(PROJECT_ROOT / "backend" / ".env")

    if not os.environ.get("GROQ_API_KEY"):
        raise SystemExit("GROQ_API_KEY is not set.")

    if RESULTS_PATH.exists():
        raise SystemExit(
            "Results already exist. Preserve or rename them before rerunning."
        )

    cases = json.loads(CASES_PATH.read_text(encoding="utf-8-sig"))
    client = Groq()

    fields = ["case_id", "expected", "actual", "match", "error_type"]

    with RESULTS_PATH.open("x", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        file.flush()

        for case in cases:
            actual = ""
            error_type = ""

            try:
                actual = review_grounding(
                    client,
                    case["answer"],
                    case["sources"],
                )
            except Exception as error:
                error_type = type(error).__name__

            row = {
                "case_id": case["case_id"],
                "expected": case["expected"],
                "actual": actual,
                "match": (
                    "yes" if actual == case["expected"]
                    else "no" if actual
                    else "not evaluated"
                ),
                "error_type": error_type,
            }

            writer.writerow(row)
            file.flush()

            print(
                f"{row['case_id']}: expected={row['expected']}, "
                f"actual={actual or 'ERROR'}"
            )

    print(f"\nSaved to {RESULTS_PATH}")


if __name__ == "__main__":
    main()