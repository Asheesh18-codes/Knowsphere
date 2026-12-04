import json
from pathlib import Path

from app.citation_placement import find_uncited_units


CASES_PATH = (
    Path(__file__).resolve().parent.parent
    / "evaluation"
    / "grounding_generated_cases.json"
)


def main():
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8-sig"))
    selected = {"GG-003", "GG-015"}

    for case in cases:
        if case["case_id"] not in selected:
            continue

        print(f"\n{case['case_id']}")
        warnings = find_uncited_units(case["answer"])

        if not warnings:
            print("No uncited units found.")

        for index, unit in enumerate(warnings, start=1):
            print(f"\nWarning {index}:\n{unit}")


if __name__ == "__main__":
    main()