import json
import os
from pathlib import Path

from dotenv import load_dotenv
from groq import Groq

from app.grounding_service import review_grounding


PROJECT_ROOT = Path(__file__).resolve().parent.parent
EVALUATION_DIR = PROJECT_ROOT / "evaluation"
OUTPUT_PATH = EVALUATION_DIR / "command_grounding_experiment.jsonl"

DATASETS = [
    (
        EVALUATION_DIR / "grounding_unseen_generated_cases.json",
        ["UQ-009", "UQ-016"],
    ),
    (
        EVALUATION_DIR / "grounding_unseen_synthetic_cases.json",
        ["GU-006"],
    ),
    (
        EVALUATION_DIR / "grounding_generated_cases.json",
        ["GG-003"],
    ),
]


def load_selected_cases():
    selected = []

    for path, wanted_ids in DATASETS:
        cases = json.loads(path.read_text(encoding="utf-8-sig"))
        by_id = {case["case_id"]: case for case in cases}

        if len(by_id) != len(cases):
            raise ValueError(f"Duplicate case IDs in {path.name}.")

        for case_id in wanted_ids:
            if case_id not in by_id:
                raise ValueError(f"{case_id} not found in {path.name}.")
            selected.append(by_id[case_id])

    return selected


def main():
    load_dotenv(PROJECT_ROOT / "backend" / ".env")

    if not os.environ.get("GROQ_API_KEY"):
        raise SystemExit("GROQ_API_KEY is not set.")

    if OUTPUT_PATH.exists():
        raise SystemExit(
            "Results already exist. Preserve or rename them before rerunning."
        )

    cases = load_selected_cases()
    client = Groq()

    with OUTPUT_PATH.open("x", encoding="utf-8") as file:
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

            result = {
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

            file.write(json.dumps(result) + "\n")
            file.flush()

            print(
                f"{result['case_id']}: "
                f"expected={result['expected']}, "
                f"actual={actual or 'ERROR'}"
            )

    print(f"\nResults saved to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()