import csv
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace

from dotenv import load_dotenv
from groq import Groq

from app.grounding_service import review_grounding


PROJECT_ROOT = Path(__file__).resolve().parent.parent
CASES_PATH = PROJECT_ROOT / "evaluation" / "grounding_generated_cases.json"
BASELINE_PATH = (
    PROJECT_ROOT / "evaluation" / "grounding_generated_results.csv"
)
OUTPUT_PATH = (
    PROJECT_ROOT / "evaluation" / "citation_association_diagnostics.csv"
)

CASE_IDS = ["GG-011", "GG-014", "GG-002", "GG-003", "GG-005"]


class CapturingCompletions:
    """Capture the response while leaving the reviewer request unchanged."""

    def __init__(self, real_completions):
        self.real_completions = real_completions
        self.response = None

    def create(self, **kwargs):
        self.response = self.real_completions.create(**kwargs)
        return self.response


def usage_value(response, field):
    usage = getattr(response, "usage", None) if response else None
    return getattr(usage, field, None) if usage else None


def main():
    load_dotenv(PROJECT_ROOT / "backend" / ".env")

    if not os.environ.get("GROQ_API_KEY"):
        raise SystemExit("GROQ_API_KEY is not set.")

    if OUTPUT_PATH.exists():
        raise SystemExit(
            "Diagnostic results already exist. Rename the existing file "
            "before running this script again."
        )

    raw_cases = CASES_PATH.read_bytes()
    dataset_hash = hashlib.sha256(raw_cases).hexdigest()
    cases = json.loads(raw_cases.decode("utf-8-sig"))

    with BASELINE_PATH.open(encoding="utf-8-sig", newline="") as file:
        baseline = list(csv.DictReader(file))

    baseline_hashes = {
        row["dataset_sha256"]
        for row in baseline
        if row["case_id"] in CASE_IDS
    }

    if baseline_hashes != {dataset_hash}:
        raise SystemExit(
            "The current case file does not match the dataset hash in "
            "the original results. Check the files before continuing."
        )

    cases_by_id = {case["case_id"]: case for case in cases}

    if len(cases_by_id) != len(cases):
        raise SystemExit("Duplicate case IDs found.")

    if any(case_id not in cases_by_id for case_id in CASE_IDS):
        raise SystemExit("One or more diagnostic cases are missing.")

    client = Groq()

    fields = [
        "case_id",
        "verdict",
        "raw_content",
        "finish_reason",
        "prompt_tokens",
        "completion_tokens",
        "total_tokens",
        "error_type",
        "error_message",
        "dataset_sha256",
    ]

    with OUTPUT_PATH.open("x", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        file.flush()

        for case_id in CASE_IDS:
            case = cases_by_id[case_id]
            capturing = CapturingCompletions(client.chat.completions)

            wrapped_client = SimpleNamespace(
                chat=SimpleNamespace(completions=capturing)
            )

            verdict = ""
            error_type = ""
            error_message = ""

            try:
                verdict = review_grounding(
                    wrapped_client,
                    case["answer"],
                    case["sources"],
                )
            except ValueError as error:
                error_type = type(error).__name__
                error_message = str(error)
            except Exception as error:
                # Avoid saving potentially sensitive provider error details.
                error_type = type(error).__name__

            response = capturing.response
            choice = (
                response.choices[0]
                if response is not None and response.choices
                else None
            )

            raw_content = (
                choice.message.content
                if choice is not None and choice.message is not None
                else None
            )

            row = {
                "case_id": case_id,
                "verdict": verdict,
                "raw_content": raw_content,
                "finish_reason": (
                    choice.finish_reason if choice is not None else ""
                ),
                "prompt_tokens": usage_value(response, "prompt_tokens"),
                "completion_tokens": usage_value(response, "completion_tokens"),
                "total_tokens": usage_value(response, "total_tokens"),
                "error_type": error_type,
                "error_message": error_message,
                "dataset_sha256": dataset_hash,
            }

            writer.writerow(row)
            file.flush()

            print(
                f"{case_id}: verdict={verdict or 'ERROR'}, "
                f"content={raw_content!r}, "
                f"finish={row['finish_reason']}, "
                f"error={error_type or 'none'}"
            )

    print(f"\nDiagnostic results saved to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()