import csv
import hashlib
import json
import os
from pathlib import Path
from time import perf_counter

from dotenv import load_dotenv
from groq import Groq

from app.grounding_service import review_grounding


PROJECT_ROOT = Path(__file__).resolve().parent.parent
INPUT_PATH = PROJECT_ROOT / "evaluation" / "grounding_generated_cases.json"
OUTPUT_PATH = (
    PROJECT_ROOT / "evaluation" / "grounding_intro_broader_results.csv"
)


def main():
    load_dotenv(PROJECT_ROOT / "backend" / ".env")

    if not os.environ.get("GROQ_API_KEY"):
        raise SystemExit("GROQ_API_KEY is not set.")

    if OUTPUT_PATH.exists():
        raise SystemExit(
            f"Results already exist at {OUTPUT_PATH}. "
            "Preserve or rename them before starting another run."
        )

    raw = INPUT_PATH.read_bytes()
    cases = json.loads(raw.decode("utf-8-sig"))

    if not isinstance(cases, list) or not cases:
        raise SystemExit("The case file must contain a non-empty list.")

    ids = [case["case_id"] for case in cases]

    if len(ids) != len(set(ids)):
        raise SystemExit("Case IDs must be unique.")

    valid_labels = {"SUPPORTED", "NEEDS_REVIEW", "ABSTENTION"}
    if any(case.get("expected") not in valid_labels for case in cases):
        raise SystemExit("A case has an invalid expected label.")

    dataset_hash = hashlib.sha256(raw).hexdigest()
    client = Groq()

    fields = [
        "case_id",
        "expected",
        "actual",
        "match",
        "elapsed_seconds",
        "error_type",
        "dataset_sha256",
        "notes",
    ]

    with OUTPUT_PATH.open("x", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        file.flush()

        for case in cases:
            expected = case["expected"]

            if expected == "ABSTENTION":
                result = {
                    "case_id": case["case_id"],
                    "expected": expected,
                    "actual": "",
                    "match": "not evaluated",
                    "elapsed_seconds": "",
                    "error_type": "",
                    "dataset_sha256": dataset_hash,
                    "notes": "Abstention excluded from cited-claim review.",
                }
            else:
                start = perf_counter()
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

                elapsed = perf_counter() - start

                result = {
                    "case_id": case["case_id"],
                    "expected": expected,
                    "actual": actual,
                    "match": (
                        "yes" if actual == expected
                        else "no" if actual
                        else "not evaluated"
                    ),
                    "elapsed_seconds": f"{elapsed:.3f}",
                    "error_type": error_type,
                    "dataset_sha256": dataset_hash,
                    "notes": "",
                }

            # Write each result immediately so earlier results remain if the
            # process is interrupted.
            writer.writerow(result)
            file.flush()

            print(
                f"{result['case_id']}: "
                f"expected={result['expected']}, "
                f"actual={result['actual'] or result['match']}"
            )

    print(f"\nResults saved to {OUTPUT_PATH}")
    print(f"Dataset SHA-256: {dataset_hash}")


if __name__ == "__main__":
    main()