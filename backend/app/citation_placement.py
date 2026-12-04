import re

from app.answer_service import extract_citation_labels, normalize_citations


LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
HEADING = re.compile(r"^\s{0,3}#{1,6}\s+")
FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
CITATION_ONLY = re.compile(
    r"^\s*\[\s*S\d+(?:\s*,\s*S\d+)*\s*\]\s*$"
)


def find_uncited_units(answer: str) -> list[str]:
    """Return text units without an attached recognized citation."""
    text = normalize_citations(answer)
    lines = text.splitlines()

    units = []
    current = []
    in_fence = False
    fence_character = None

    def save_current():
        if current:
            units.append("\n".join(current).strip())
            current.clear()

    for line in lines:
        fence_match = FENCE.match(line)

        if fence_match:
            marker = fence_match.group(1)

            if not in_fence:
                save_current()
                in_fence = True
                fence_character = marker[0]
            elif marker[0] == fence_character:
                in_fence = False
                fence_character = None

            continue

        if in_fence:
            continue

        if not line.strip():
            save_current()
            continue

        if HEADING.match(line):
            save_current()
            continue

        if CITATION_ONLY.match(line) and current:
            # Attach a standalone citation to the immediately preceding unit.
            current.append(line)
            continue

        if LIST_ITEM.match(line):
            save_current()
            current.append(line)
            continue

        # A non-list line can continue the current paragraph or list item.
        current.append(line)

    save_current()

    return [
        unit
        for unit in units
        if not extract_citation_labels(unit)
    ]