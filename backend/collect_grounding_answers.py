import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


PROJECT_ROOT = Path(__file__).resolve().parent.parent
INPUT_PATH = (
    PROJECT_ROOT / "evaluation" / "grounding_unseen_questions.json"
)
OUTPUT_PATH = (
    PROJECT_ROOT / "evaluation" / "grounding_unseen_responses.jsonl"
)
ASK_URL = "http://127.0.0.1:8000/ask"


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def write_event(file, event):
    file.write(json.dumps(event, ensure_ascii=False) + "\n")
    file.flush()


def main():
    if OUTPUT_PATH.exists():
        raise SystemExit(
            f"Output already exists: {OUTPUT_PATH}. "
            "Preserve it before starting another collection."
        )

    raw_questions = INPUT_PATH.read_bytes()
    question_hash = hashlib.sha256(raw_questions).hexdigest()
    questions = json.loads(raw_questions.decode("utf-8-sig"))

    if not isinstance(questions, list) or not questions:
        raise SystemExit("Question file must contain a non-empty list.")

    ids = [item["question_id"] for item in questions]
    if len(ids) != len(set(ids)):
        raise SystemExit("Question IDs must be unique.")

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    # The exclusive mode prevents accidentally overwriting a previous run.
    with OUTPUT_PATH.open("x", encoding="utf-8") as file:
        for item in questions:
            question_id = item["question_id"]

            # Record the attempt before making the request. If interrupted,
            # this shows that the outcome may be unknown.
            write_event(
                file,
                {
                    "event": "request_started",
                    "question_id": question_id,
                    "question": item["question"],
                    "question_set_sha256": question_hash,
                    "timestamp_utc": timestamp(),
                },
            )

            body = json.dumps(
                {
                    "question": item["question"],
                    "top_k": 5,
                }
            ).encode("utf-8")

            request = Request(
                ASK_URL,
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )

            try:
                with urlopen(request, timeout=180) as response:
                    payload = json.loads(response.read().decode("utf-8"))

                write_event(
                    file,
                    {
                        "event": "response_received",
                        "question_id": question_id,
                        "timestamp_utc": timestamp(),
                        "response": payload,
                    },
                )

                print(f"{question_id}: response saved", flush=True)

            except HTTPError as error:
                write_event(
                    file,
                    {
                        "event": "request_failed",
                        "question_id": question_id,
                        "timestamp_utc": timestamp(),
                        "error_type": "HTTPError",
                        "http_status": error.code,
                    },
                )
                print(f"{question_id}: HTTP {error.code}", flush=True)

            except (URLError, TimeoutError, OSError, ValueError) as error:
                write_event(
                    file,
                    {
                        "event": "request_failed",
                        "question_id": question_id,
                        "timestamp_utc": timestamp(),
                        "error_type": type(error).__name__,
                    },
                )
                print(
                    f"{question_id}: {type(error).__name__}",
                    flush=True,
                )

    print(f"\nSaved collection to: {OUTPUT_PATH}")
    print(f"Question-set SHA-256: {question_hash}")


if __name__ == "__main__":
    main()