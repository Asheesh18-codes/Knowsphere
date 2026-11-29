from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DOCUMENTS_DIR = PROJECT_ROOT / "knowledge_base_docs"


def list_documents() -> list[dict]:
    """List Markdown documents in the local knowledge-base folder."""
    if not DOCUMENTS_DIR.is_dir():
        return []

    documents = []

    for path in sorted(DOCUMENTS_DIR.glob("*.md")):
        if path.name.lower() == "readme.md":
            continue

        documents.append(
            {
                "filename": path.name,
                "size_bytes": path.stat().st_size,
            }
        )

    return documents