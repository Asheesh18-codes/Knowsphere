import json
import os
import re
import tempfile
from pathlib import Path
from threading import Lock

from app.chunk_builder import build_chunks
from app.document_reader import read_markdown_document
from app.embedding_service import EMBEDDING_MODEL, embed_texts
from app.section_splitter import split_markdown_sections


PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DOCUMENTS_DIR = PROJECT_ROOT / "knowledge_base_docs"
INDEX_PATH = PROJECT_ROOT / "backend" / "data" / "embedded_chunks.json"
DELETED_DOCUMENTS_DIR = PROJECT_ROOT / "backend" / "data" / "deleted_documents"

MAX_FILE_BYTES = 1_000_000
FILENAME_PATTERN = re.compile(r"^\d{2}_[A-Za-z0-9_-]+\.md$")
UPLOAD_LOCK = Lock()


def index_markdown_upload(
    filename: str,
    content: bytes,
    model,
) -> dict:
    """Save and index one Markdown document for local single-user use."""
    if not FILENAME_PATTERN.fullmatch(filename):
        raise ValueError(
            "Use a filename such as 09_my_notes.md: two digits, "
            "an underscore, and a .md extension."
        )

    if not content:
        raise ValueError("The file is empty.")

    if len(content) > MAX_FILE_BYTES:
        raise ValueError("The file must be no larger than 1 MB.")

    try:
        content.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ValueError("The Markdown file must use UTF-8 encoding.") from error

    if not INDEX_PATH.is_file():
        raise ValueError("The existing embedding file was not found.")

    DOCUMENTS_DIR.mkdir(parents=True, exist_ok=True)
    target = DOCUMENTS_DIR / filename

    # Protect this process from simultaneous uploads.
    with UPLOAD_LOCK:
        if target.exists():
            raise ValueError("A document with this filename already exists.")

        existing_chunks = json.loads(INDEX_PATH.read_text(encoding="utf-8"))

        if not isinstance(existing_chunks, list) or not existing_chunks:
            raise ValueError("The existing embedding file is empty or invalid.")

        if any(
            chunk.get("embedding_model") != EMBEDDING_MODEL
            for chunk in existing_chunks
        ):
            raise ValueError(
                "The existing index uses a different embedding model."
            )

        # Save without overwriting an existing file.
        try:
            with target.open("xb") as file:
                file.write(content)

            document = read_markdown_document(target)
            sections = split_markdown_sections(document)
            chunks = build_chunks(sections)

            if not chunks:
                raise ValueError("The document has no non-empty ## sections.")

            vectors = embed_texts(
                model,
                [chunk["embedding_text"] for chunk in chunks],
            )

            if len(vectors) != len(chunks):
                raise ValueError("The number of vectors does not match the chunks.")

            expected_dimensions = len(existing_chunks[0]["embedding"])
            if any(len(vector) != expected_dimensions for vector in vectors):
                raise ValueError("Embedding dimensions do not match the index.")

            new_chunks = [
                {
                    **chunk,
                    "embedding_model": EMBEDDING_MODEL,
                    "embedding_dimensions": len(vector),
                    "embedding": vector,
                }
                for chunk, vector in zip(chunks, vectors)
            ]

            existing_ids = {chunk["chunk_id"] for chunk in existing_chunks}
            if any(chunk["chunk_id"] in existing_ids for chunk in new_chunks):
                raise ValueError("A chunk ID already exists in the index.")

            # Write a temporary file beside the index, then replace the index.
            # This avoids leaving a partly written JSON file on failure.
            temporary_path = None
            try:
                with tempfile.NamedTemporaryFile(
                    mode="w",
                    encoding="utf-8",
                    dir=INDEX_PATH.parent,
                    suffix=".tmp",
                    delete=False,
                ) as temp_file:
                    temporary_path = Path(temp_file.name)
                    json.dump(
                        existing_chunks + new_chunks,
                        temp_file,
                        ensure_ascii=False,
                    )

                os.replace(temporary_path, INDEX_PATH)
            finally:
                if temporary_path is not None and temporary_path.exists():
                    temporary_path.unlink()

        except Exception:
            # Remove the newly created file if processing fails.
            if target.exists():
                target.unlink()
            raise

    return {
        "filename": filename,
        "status": "ready",
        "chunks_added": len(new_chunks),
    }

def delete_indexed_document(filename: str) -> dict:
    """Remove a document from the active collection and search index."""
    if not FILENAME_PATTERN.fullmatch(filename):
        raise ValueError("Invalid document filename.")

    target = DOCUMENTS_DIR / filename

    with UPLOAD_LOCK:
        if not target.is_file():
            raise FileNotFoundError("Document not found.")

        if not INDEX_PATH.is_file():
            raise ValueError("The embedding index was not found.")

        chunks = json.loads(INDEX_PATH.read_text(encoding="utf-8"))

        if not isinstance(chunks, list):
            raise ValueError("The embedding index is invalid.")

        remaining = [
            chunk for chunk in chunks
            if chunk.get("filename") != filename
        ]

        removed_count = len(chunks) - len(remaining)

        if removed_count == 0:
            raise ValueError(
                "No indexed chunks were found for this document. "
                "The file was not deleted."
            )

        # Your current search loader and upload service expect a non-empty index.
        if not remaining:
            raise ValueError(
                "Cannot delete the last indexed document yet."
            )

        DELETED_DOCUMENTS_DIR.mkdir(parents=True, exist_ok=True)

        # Use a unique backup name so a previous deleted file isn't overwritten.
        with tempfile.NamedTemporaryFile(
            dir=DELETED_DOCUMENTS_DIR,
            prefix=f"{target.stem}_",
            suffix=".md",
            delete=False,
        ) as backup_file:
            backup_path = Path(backup_file.name)

        temporary_index = None
        moved_to_backup = False

        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=INDEX_PATH.parent,
                suffix=".tmp",
                delete=False,
            ) as temp_file:
                temporary_index = Path(temp_file.name)
                json.dump(remaining, temp_file, ensure_ascii=False)

            # Move the source file out of the active document folder.
            os.replace(target, backup_path)
            moved_to_backup = True

            try:
                # Replace the index only after the new version is fully written.
                os.replace(temporary_index, INDEX_PATH)
            except OSError:
                # Restore the document if the index replacement fails.
                os.replace(backup_path, target)
                moved_to_backup = False
                raise

        finally:
            if temporary_index is not None and temporary_index.exists():
                temporary_index.unlink()

            # Remove the empty placeholder if the source was never moved.
            if not moved_to_backup and backup_path.exists():
                backup_path.unlink()

    return {
        "filename": filename,
        "chunks_removed": removed_count,
        "status": "deleted",
    }