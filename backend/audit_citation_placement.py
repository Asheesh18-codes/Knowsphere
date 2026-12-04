import hashlib
import json
from pathlib import Path

from app.citation_placement import find_uncited_units


PROJECT_ROOT = Path(__file__).resolve().parent.parent
EVALUATION_DIR = PROJECT_ROOT / "evaluation"

DATASETS = [
    EVALUATION_DIR / "grounding_generated_cases.json",
    EVALUATION_DIR / "citation_intro_cases.json",
]

OUTPUT_PATH = EVALUATION_DIR / "citation_placement_audit.jsonl"


def main():
    if OUTPUT_PATH.exists():
        raise SystemExit(
            "Audit output already exists. Preserve or rename it "
            "before running again."
        )

    records = []
    seen_ids = set()

    for path in DATASETS:
        raw = path.read_bytes()
        dataset_hash = hashlib.sha256(raw).hexdigest()
        cases = json.loads(raw.decode("utf-8-sig"))

        if not isinstance(cases, list):
            raise SystemExit(f"{path.name} must contain a list.")

        for case in cases:
            case_id = case["case_id"]

            if case_id in seen_ids:
                raise SystemExit(f"Duplicate case ID: {case_id}")
            seen_ids.add(case_id)

            if case.get("expected") == "ABSTENTION":
                records.append(
                    {
                        "case_id": case_id,
                        "dataset": path.name,
                        "dataset_sha256": dataset_hash,
                        "status": "excluded_abstention",
                        "answer": case["answer"],
                        "warnings": [],
                    }
                )
                continue

            records.append(
                {
                    "case_id": case_id,
                    "dataset": path.name,
                    "dataset_sha256": dataset_hash,
                    "status": "checked",
                    "answer": case["answer"],
                    "warnings": find_uncited_units(case["answer"]),
                }
            )

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT_PATH.open("x", encoding="utf-8") as file:
        for record in records:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")

    checked = sum(record["status"] == "checked" for record in records)
    excluded = sum(
        record["status"] == "excluded_abstention"
        for record in records
    )

    print(f"Checked: {checked}")
    print(f"Abstentions excluded: {excluded}")
    print(f"Saved to: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()