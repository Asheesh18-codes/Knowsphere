import csv
import os
from pathlib import Path
from time import perf_counter

from dotenv import load_dotenv
from groq import Groq

from app.ambiguity_service import classify_question


PROJECT_ROOT = Path(__file__).resolve().parent.parent
INPUT_PATH = PROJECT_ROOT / "evaluation" / "ambiguity_unseen_test.csv"
OUTPUT_PATH = PROJECT_ROOT / "evaluation" / "ambiguity_unseen_results.csv"


def main():
    load_dotenv(PROJECT_ROOT / "backend" / ".env")

    if not os.environ.get("GROQ_API_KEY"):
        raise SystemExit("GROQ_API_KEY is not set.")

    if not INPUT_PATH.exists():
        raise SystemExit(f"Question file not found: {INPUT_PATH}")

    if OUTPUT_PATH.exists():
        raise SystemExit(
            f"Results already exist at {OUTPUT_PATH}. "
            "Rename the existing file before running another evaluation."
        )

    with INPUT_PATH.open(encoding="utf-8-sig", newline="") as file:
        questions = list(csv.DictReader(file))

    required_columns = {
        "question_id",
        "question",
        "expected_classification",
    }

    if not questions or not required_columns.issubset(questions[0]):
        raise SystemExit("Question file is empty or missing required columns.")

    ids = [row["question_id"] for row in questions]
    if len(ids) != len(set(ids)):
        raise SystemExit("Question IDs must be unique.")

    client = Groq()
    results = []

    for row in questions:
        question_id = row["question_id"]
        expected = row["expected_classification"].strip().upper()

        if expected not in {"CLEAR", "AMBIGUOUS"}:
            raise SystemExit(f"Invalid expected classification for {question_id}.")

        start = perf_counter()
        actual = ""
        error_type = ""

        try:
            actual = classify_question(client, row["question"])
        except Exception as error:
            # Keep the failed attempt without printing credentials.
            error_type = type(error).__name__

        elapsed = perf_counter() - start

        results.append(
            {
                "question_id": question_id,
                "expected_classification": expected,
                "actual_classification": actual,
                "match": (
                    "yes" if actual == expected
                    else "no" if actual
                    else "not evaluated"
                ),
                "elapsed_seconds": f"{elapsed:.3f}",
                "error_type": error_type,
                "notes": "",
            }
        )

        print(
            f"{question_id}: expected={expected}, "
            f"actual={actual or 'ERROR'}, "
            f"time={elapsed:.3f}s"
        )

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT_PATH.open("x", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=results[0].keys())
        writer.writeheader()
        writer.writerows(results)

    print(f"\nSaved {len(results)} rows to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()