import json
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
EVALUATION_DIR = PROJECT_ROOT / "evaluation"

QUESTIONS_PATH = EVALUATION_DIR / "grounding_unseen_questions.json"
RESPONSES_PATH = EVALUATION_DIR / "grounding_unseen_responses.jsonl"
OUTPUT_PATH = EVALUATION_DIR / "grounding_unseen_generated_cases.json"


# These are the labels we reviewed together. If your final reviewed
# labels differ, update this mapping before creating the case file.
LABELS = {
    "UQ-001": "SUPPORTED",
    "UQ-002": "SUPPORTED",
    "UQ-003": "BORDERLINE",
    "UQ-004": "SUPPORTED",
    "UQ-005": "SUPPORTED",
    "UQ-006": "SUPPORTED",
    "UQ-007": "SUPPORTED",
    "UQ-008": "SUPPORTED",
    "UQ-009": "NEEDS_REVIEW",
    "UQ-010": "SUPPORTED",
    "UQ-011": "SUPPORTED",
    "UQ-012": "SUPPORTED",
    "UQ-013": "BORDERLINE",
    "UQ-014": "SUPPORTED",
    "UQ-015": "NEEDS_REVIEW",
    "UQ-016": "SUPPORTED",
    "UQ-017": "ABSTENTION",
    "UQ-018": "ABSTENTION",
    "UQ-019": "ABSTENTION",
    "UQ-020": "ABSTENTION",
}

NOTES = {
    "UQ-003": (
        "EXPLAIN is recommended, but confirming planner appropriateness "
        "is an interpretation of the cited wording."
    ),
    "UQ-009": (
        "The cited example shows EX 300 but does not explicitly explain "
        "its expiration units."
    ),
    "UQ-013": (
        "The source says splitting continues when needed; the specific "
        "too-large condition is not explicit."
    ),
    "UQ-015": (
        "The answer asserts a guarantee not established by the cited "
        "quality checks and describes an unsupported retrieve-then-split order."
    ),
}


def main():
    if OUTPUT_PATH.exists():
        raise SystemExit(
            f"Output already exists: {OUTPUT_PATH}. "
            "Preserve it before creating another case file."
        )

    questions = json.loads(QUESTIONS_PATH.read_text(encoding="utf-8-sig"))
    questions_by_id = {item["question_id"]: item for item in questions}

    if len(questions_by_id) != len(questions):
        raise SystemExit("Duplicate question IDs found.")

    if set(questions_by_id) != set(LABELS):
        raise SystemExit(
            "Question IDs do not match the reviewed label mapping."
        )

    events = [
        json.loads(line)
        for line in RESPONSES_PATH.read_text(
            encoding="utf-8-sig"
        ).splitlines()
        if line.strip()
    ]

    starts = {}
    responses = {}
    failures = set()

    for event in events:
        question_id = event.get("question_id")

        if event.get("event") == "request_started":
            if question_id in starts:
                raise SystemExit(
                    f"Multiple starts found for {question_id}; "
                    "review attempts manually."
                )
            starts[question_id] = event

        elif event.get("event") == "response_received":
            if question_id in responses:
                raise SystemExit(
                    f"Multiple responses found for {question_id}; "
                    "review attempts manually."
                )
            responses[question_id] = event["response"]

        elif event.get("event") == "request_failed":
            failures.add(question_id)

    if failures:
        raise SystemExit(
            "Collection contains failures; review them before preparing cases."
        )

    if set(starts) != set(LABELS) or set(responses) != set(LABELS):
        raise SystemExit(
            "Expected one start and one response for each reviewed question."
        )

    cases = []

    for question_id in sorted(LABELS):
        question = questions_by_id[question_id]
        start = starts[question_id]
        response = responses[question_id]

        if start.get("question") != question["question"]:
            raise SystemExit(
                f"Collected question differs from the reviewed file: {question_id}"
            )

        answer = response.get("answer")
        sources = response.get("sources")

        if not isinstance(answer, str) or not answer.strip():
            raise SystemExit(f"Missing answer for {question_id}.")

        if not isinstance(sources, list):
            raise SystemExit(f"Invalid sources for {question_id}.")

        cases.append(
            {
                "case_id": question_id,
                "question": question["question"],
                "answer": answer,
                "sources": sources,
                "expected": LABELS[question_id],
                "citation_warning": response.get("citation_warning"),
                "notes": NOTES.get(question_id, ""),
            }
        )

    with OUTPUT_PATH.open("x", encoding="utf-8") as file:
        json.dump(cases, file, ensure_ascii=False, indent=2)
        file.write("\n")

    print(f"Saved {len(cases)} cases to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()