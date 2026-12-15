import json
from pathlib import Path

baseline_path = Path("../evaluation/followup_latency_1.json")
experiment_path = Path("../evaluation/followup_experiment_1.json")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


baseline = load(baseline_path)
experiment = load(experiment_path)

for key in ("dataset_sha256", "corpus_sha256", "model"):
    if baseline["metadata"].get(key) != experiment["metadata"].get(key):
        raise SystemExit(f"Cannot compare: {key} differs.")

baseline_cases = {case["id"]: case for case in baseline["cases"]}
experiment_cases = {case["id"]: case for case in experiment["cases"]}

if baseline_cases.keys() != experiment_cases.keys():
    raise SystemExit("Cannot compare: case IDs differ.")


def summary(case):
    score = case.get("score") or {}

    return {
        "outcome": case.get("outcome"),
        "status_match": score.get("status_match"),
        "all_expected_found": score.get("all_expected_found"),
        "scope_violations": score.get("scope_violations"),
        "unknown_labels": score.get("unknown_labels"),
        "missing_citation": score.get("missing_citation"),
        "citation_warning": score.get("citation_warning"),
        "question_seconds": case.get("question_latency_seconds"),
    }


for case_id in sorted(baseline_cases):
    old = baseline_cases[case_id]
    new = experiment_cases[case_id]

    print(f"\n{case_id} ({new['category']})")
    print("  baseline:  ", summary(old))
    print("  experiment:", summary(new))