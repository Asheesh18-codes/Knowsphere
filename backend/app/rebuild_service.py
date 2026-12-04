import json
import math
import os
import tempfile
from pathlib import Path

from app.chunk_builder import build_chunks
from app.document_reader import read_markdown_document
from app.embedding_service import EMBEDDING_MODEL, embed_texts
from app.index_consistency import check_index_consistency
from app.section_splitter import split_markdown_sections


PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DOCUMENTS_DIR = PROJECT_ROOT / "knowledge_base_docs"
INDEX_PATH = PROJECT_ROOT / "backend" / "data" / "embedded_chunks.json"


def rebuild_index(
    model,
    documents_dir: Path = DOCUMENTS_DIR,
    index_path: Path = INDEX_PATH,
) -> dict:
    """Build and validate a new index before replacing the active index.

    Run this while the application server is stopped. This function does
    not coordinate with uploads or deletions in another process.
    """
    if not documents_dir.is_dir():
        raise FileNotFoundError(
            f"Document folder not found: {documents_dir}"
        )

    document_paths = sorted(
        path
        for path in documents_dir.glob("*.md")
        if path.is_file() and path.name.lower() != "readme.md"
    )

    if not document_paths:
        raise ValueError("No Markdown documents were found.")

    all_chunks = []
    document_counts = {}

    for path in document_paths:
        try:
            document = read_markdown_document(path)
            sections = split_markdown_sections(document)
            chunks = build_chunks(sections)
        except (OSError, UnicodeError, ValueError, KeyError) as error:
            raise ValueError(
                f"Could not process {path.name}: {error}"
            ) from error

        if not chunks:
            raise ValueError(
                f"No non-empty sections found in {path.name}."
            )

        document_counts[path.name] = len(chunks)
        all_chunks.extend(chunks)

    chunk_ids = [chunk["chunk_id"] for chunk in all_chunks]

    if len(chunk_ids) != len(set(chunk_ids)):
        raise ValueError("Duplicate chunk IDs were generated.")

    vectors = embed_texts(
        model,
        [chunk["embedding_text"] for chunk in all_chunks],
    )

    if len(vectors) != len(all_chunks):
        raise ValueError(
            "The number of embeddings does not match the chunks."
        )

    dimensions = set()

    for vector in vectors:
        if not isinstance(vector, list) or not vector:
            raise ValueError("An embedding is empty or invalid.")

        if any(
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            for value in vector
        ):
            raise ValueError("An embedding contains an invalid value.")

        dimensions.add(len(vector))

    if len(dimensions) != 1:
        raise ValueError("Embedding dimensions are inconsistent.")

    embedded_chunks = [
        {
            **chunk,
            "embedding_model": EMBEDDING_MODEL,
            "embedding_dimensions": len(vector),
            "embedding": vector,
        }
        for chunk, vector in zip(all_chunks, vectors)
    ]

    index_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None

    try:
        # Place the temporary file beside the active index so os.replace
        # operates within the same filesystem.
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=index_path.parent,
            prefix="rebuild_",
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)

            json.dump(
                embedded_chunks,
                temporary_file,
                ensure_ascii=False,
                allow_nan=False,
            )

        report = check_index_consistency(
            documents_dir,
            temporary_path,
        )

        if not report["healthy"]:
            raise ValueError(
                "The newly built index failed the consistency check: "
                f"{report}"
            )

        # The active index is replaced only after all preceding steps pass.
        os.replace(temporary_path, index_path)

    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()

    return {
        "document_count": len(document_paths),
        "chunk_count": len(embedded_chunks),
        "embedding_model": EMBEDDING_MODEL,
        "embedding_dimensions": next(iter(dimensions)),
        "documents": document_counts,
        "index_path": str(index_path),
    }