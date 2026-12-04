import json

from app.document_reader import read_markdown_document
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DOCUMENTS_DIR = PROJECT_ROOT / "knowledge_base_docs"
INDEX_PATH = PROJECT_ROOT / "backend" / "data" / "embedded_chunks.json"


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

def get_document_details(filename: str) -> dict:
    """Read one document and report its indexed sections."""

    # Accept a filename only, not a path.
    if (
        not filename
        or "/" in filename
        or "\\" in filename
        or filename in {".", ".."}
        or not filename.lower().endswith(".md")
        or filename.lower() == "readme.md"
    ):
        raise ValueError("Invalid document filename.")

    documents_dir = DOCUMENTS_DIR.resolve()
    path = documents_dir / filename

    # Ensure the resolved file remains inside the document folder.
    resolved_path = path.resolve()

    if resolved_path.parent != documents_dir:
        raise ValueError("Invalid document filename.")

    if not resolved_path.is_file():
        raise FileNotFoundError("Document not found.")

    document = read_markdown_document(resolved_path)

    try:
        chunks = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise RuntimeError("The embedding index could not be read.") from error

    if not isinstance(chunks, list) or any(
        not isinstance(chunk, dict) for chunk in chunks
    ):
        raise RuntimeError("The embedding index has an invalid format.")

    document_chunks = [
        chunk for chunk in chunks
        if chunk.get("filename") == filename
    ]

    return {
        "filename": filename,
        "title": document["title"],
        "content": document["content"],
        "chunk_count": len(document_chunks),
        "indexed_headings": [
            chunk.get("heading", "")
            for chunk in document_chunks
        ],
    }