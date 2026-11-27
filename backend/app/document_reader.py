from pathlib import Path


def read_markdown_document(file_path: str | Path) -> dict[str, str]:
    """Read a UTF-8 Markdown file and extract its first level-one heading."""
    path = Path(file_path)

    if path.suffix.lower() != ".md":
        raise ValueError("Only Markdown files with a .md extension are supported.")

    content = path.read_text(encoding="utf-8").strip()

    if not content:
        raise ValueError(f"The document is empty: {path.name}")

    title = None
    for line in content.splitlines():
        if line.startswith("# ") and line[2:].strip():
            title = line[2:].strip()
            break

    if title is None:
        raise ValueError(f"No level-one Markdown heading found in: {path.name}")

    return {
        "filename": path.name,
        "title": title,
        "content": content,
    }