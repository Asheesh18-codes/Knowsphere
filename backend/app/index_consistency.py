import json
from collections import Counter
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DOCUMENTS_DIR = PROJECT_ROOT / "knowledge_base_docs"
INDEX_PATH = PROJECT_ROOT / "backend" / "data" / "embedded_chunks.json"


def check_index_consistency(
    documents_dir: Path = DOCUMENTS_DIR,
    index_path: Path = INDEX_PATH,
) -> dict:
    """Compare active Markdown documents with the embedded chunk index.

    This function only reads files. It does not repair or rebuild the index.
    """
    if not documents_dir.is_dir():
        raise FileNotFoundError(
            f"Document folder not found: {documents_dir}"
        )

    if not index_path.is_file():
        raise FileNotFoundError(
            f"Embedding index not found: {index_path}"
        )

    try:
        chunks = json.loads(index_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise ValueError(
            f"Embedding index is not valid UTF-8 JSON: {index_path}"
        ) from error

    if not isinstance(chunks, list):
        raise ValueError("Embedding index must contain a JSON list.")

    # The current search loader also requires a non-empty index.
    if not chunks:
        raise ValueError("Embedding index is empty.")

    documents = {
        path.name
        for path in documents_dir.glob("*.md")
        if path.is_file() and path.name.lower() != "readme.md"
    }

    indexed_filenames = set()
    chunk_ids = []
    invalid_chunks = []

    for position, chunk in enumerate(chunks, start=1):
        if not isinstance(chunk, dict):
            invalid_chunks.append(
                {
                    "position": position,
                    "problem": "Chunk is not an object.",
                }
            )
            continue

        filename = chunk.get("filename")
        chunk_id = chunk.get("chunk_id")

        if isinstance(filename, str) and filename.strip():
            indexed_filenames.add(filename)
        else:
            invalid_chunks.append(
                {
                    "position": position,
                    "problem": "Missing or invalid filename.",
                }
            )

        if isinstance(chunk_id, str) and chunk_id.strip():
            chunk_ids.append(chunk_id)
        else:
            invalid_chunks.append(
                {
                    "position": position,
                    "problem": "Missing or invalid chunk ID.",
                }
            )

    duplicate_chunk_ids = sorted(
        chunk_id
        for chunk_id, count in Counter(chunk_ids).items()
        if count > 1
    )

    documents_without_chunks = sorted(documents - indexed_filenames)
    missing_documents = sorted(indexed_filenames - documents)

    healthy = not any(
        [
            documents_without_chunks,
            missing_documents,
            duplicate_chunk_ids,
            invalid_chunks,
        ]
    )

    return {
        "healthy": healthy,
        "document_count": len(documents),
        "chunk_count": len(chunks),
        "documents_without_chunks": documents_without_chunks,
        "missing_documents": missing_documents,
        "duplicate_chunk_ids": duplicate_chunk_ids,
        "invalid_chunks": invalid_chunks,
    }