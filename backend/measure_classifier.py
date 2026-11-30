import csv
import os
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace

from dotenv import load_dotenv
from groq import Groq

from app.ambiguity_service import classify_question


BACKEND_DIR = Path(__file__).resolve().parent
OUTPUT_PATH = (
    BACKEND_DIR.parent / "evaluation" / "classifier_measurements.csv"
)

QUESTIONS = [
    ("V2-019", "What should I do about the index?"),
    ("V2-020", "Should I increase the overlap?"),
    (
        "V2-001",
        "Which PostgreSQL index type does the guide name as its default choice?",
    ),
    (
        "V2-010",
        "What Redis command in the example increments the user 42 rate counter?",
    ),
    (
        "V2-018",
        "Which cloud region hosts the current KnowSphere deployment?",
    ),
]

RUNS_PER_QUESTION = 2


class MeasuredCompletions:
    """Wrap Groq's completion call to capture timing and reported usage."""

    def __init__(self, real_completions):
        self.real_completions = real_completions
        self.elapsed_seconds = None
        self.response = None

    def create(self, **kwargs):
        start = perf_counter()
        try:
            self.response = self.real_completions.create(**kwargs)
            return self.response
        finally:
            self.elapsed_seconds = perf_counter() - start


def usage_value(response, field):
    usage = getattr(response, "usage", None)
    return getattr(usage, field, None) if usage else None


def main():
    load_dotenv(BACKEND_DIR / ".env")

    if not os.environ.get("GROQ_API_KEY"):
        raise SystemExit("GROQ_API_KEY is not set.")

    if OUTPUT_PATH.exists():
        raise SystemExit(
            f"{OUTPUT_PATH} already exists. Rename it before running "
            "another measurement so previous results are preserved."
        )

    client = Groq()
    rows = []

    for question_id, question in QUESTIONS:
        for run_number in range(1, RUNS_PER_QUESTION + 1):
            measured = MeasuredCompletions(client.chat.completions)
            wrapped_client = SimpleNamespace(
                chat=SimpleNamespace(completions=measured)
            )

            classification = ""
            error_type = ""

            try:
                classification = classify_question(wrapped_client, question)
            except Exception as error:
                # Record the error type without printing the API key or
                # potentially sensitive request details.
                error_type = type(error).__name__

            response = measured.response
            choice = response.choices[0] if response and response.choices else None

            row = {
                "question_id": question_id,
                "run": run_number,
                "classification": classification,
                "elapsed_seconds": (
                    f"{measured.elapsed_seconds:.3f}"
                    if measured.elapsed_seconds is not None
                    else ""
                ),
                "finish_reason": (
                    getattr(choice, "finish_reason", "") if choice else ""
                ),
                "prompt_tokens": usage_value(response, "prompt_tokens"),
                "completion_tokens": usage_value(response, "completion_tokens"),
                "total_tokens": usage_value(response, "total_tokens"),
                "error_type": error_type,
            }
            rows.append(row)

            print(
                f"{question_id} run {run_number}: "
                f"{classification or 'ERROR'} | "
                f"{row['elapsed_seconds']} seconds"
            )

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT_PATH.open("x", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nSaved {len(rows)} measurements to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()