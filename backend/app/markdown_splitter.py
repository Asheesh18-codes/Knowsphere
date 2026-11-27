def split_markdown_sections(document: dict[str, str]) -> list[dict]:
    """Split a document at level-two Markdown headings."""
    sections = []
    current_heading = None
    current_lines = []

    def save_section():
        if current_heading is None:
            return

        text = "\n".join(current_lines).strip()
        if text:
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
        if line.startswith("## "):
            save_section()
            current_heading = line[3:].strip()
            current_lines = [line]
        elif current_heading is not None:
            current_lines.append(line)

    save_section()
    return sections