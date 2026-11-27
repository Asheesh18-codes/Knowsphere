import re


def split_markdown_sections(document: dict[str, str]) -> list[dict]:
    """Split a document at level-two headings, preserving source details."""
    sections = []
    current_heading = None
    current_lines = []
    in_code_block = False

    def save_section():
        text = "\n".join(current_lines).strip()

        if current_heading is not None and text:
            sections.append(
                {
                    "filename": document["filename"],
                    "document_title": document["title"],
                    "heading": current_heading,
                    "section_order": len(sections) + 1,
                    "text": text,
                }
            )

    for line in document["content"].splitlines():
        # Ignore headings inside fenced Markdown code blocks.
        if re.match(r"^\s*(`{3,}|~{3,})", line):
            in_code_block = not in_code_block

        if not in_code_block and re.match(r"^##\s+", line):
            save_section()
            current_heading = re.sub(r"^##\s+", "", line).strip()
            current_lines = [line]
        elif current_heading is not None:
            current_lines.append(line)

    save_section()
    return sections