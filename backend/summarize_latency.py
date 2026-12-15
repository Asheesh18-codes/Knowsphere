import json
import statistics
from pathlib import Path

files = sorted(Path("../evaluation").glob("latency_run_*.json"))

if not files:
    raise SystemExit("No latency_run_*.json files found.")

case_times = []
stages = {}
errors = 0

for path in files:
    report = json.loads(path.read_text(encoding="utf-8"))

    for case in report["cases"]:
        if case.get("outcome") != "completed":
            errors += 1
            continue

        case_times.append(case["latency_seconds"])

        for name, values in case.get("stage_times_seconds", {}).items():
            stages.setdefault(name, []).extend(values)

def show(name, values):
    if values:
        print(
            f"{name}: n={len(values)}, "
            f"median={statistics.median(values):.3f}s, "
            f"min={min(values):.3f}s, max={max(values):.3f}s"
        )
        
print(f"Runs: {len(files)} | Failed cases: {errors}")
show("End-to-end evaluation case", case_times)

for name, values in sorted(stages.items()):
    show(name, values)

print("\nSuccessful cases by category:")

for category in sorted({
    case["category"]
    for path in files
    for case in json.loads(path.read_text(encoding="utf-8"))["cases"]
}):
    values = []

    for path in files:
        report = json.loads(path.read_text(encoding="utf-8"))
        values.extend(
            case["latency_seconds"]
            for case in report["cases"]
            if case.get("outcome") == "completed"
            and case.get("category") == category
        )

    show(category, values)