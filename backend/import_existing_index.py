import argparse
import json
import math
import os
import uuid
from collections import defaultdict
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.chunk_builder import build_chunks
from app.document_reader import read_markdown_document
from app.models import Document, DocumentChunk, Workspace
from app.section_splitter import split_markdown_sections


BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent
DOCUMENTS_DIR = PROJECT_ROOT / "knowledge_base_docs"
INDEX_PATH = BACKEND_DIR / "data" / "embedded_chunks.json"

EXPECTED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
EXPECTED_DIMENSIONS = 384


def prepare_import() -> tuple[list[dict], list[dict]]:
    """Read and validate the source documents and existing index."""
    if not DOCUMENTS_DIR.is_dir():
        raise FileNotFoundError("Document folder not found.")

    chunks = json.loads(INDEX_PATH.read_text(encoding="utf-8"))

    if not isinstance(chunks, list) or not chunks:
        raise ValueError("The embedding index must be a non-empty list.")

    paths = sorted(
        path
        for path in DOCUMENTS_DIR.glob("*.md")
        if path.is_file() and path.name.lower() != "readme.md"
    )

    if not paths:
        raise ValueError("No Markdown documents found.")

    documents = []
    rebuilt_chunks = []

    for path in paths:
        # Reject links outside the active document directory.
        if path.resolve().parent != DOCUMENTS_DIR.resolve():
            raise ValueError(f"Document is outside the folder: {path.name}")

        document = read_markdown_document(path)
        sections = split_markdown_sections(document)
        expected_chunks = build_chunks(sections)

        if not expected_chunks:
            raise ValueError(f"No indexable sections found: {path.name}")

        documents.append(
            {
                "filename": path.name,
                "title": document["title"],
                "storage_location": str(path.resolve()),
            }
        )
        rebuilt_chunks.extend(expected_chunks)

    expected_by_id = {chunk["chunk_id"]: chunk for chunk in rebuilt_chunks}

    if len(expected_by_id) != len(rebuilt_chunks):
        raise ValueError("Duplicate IDs generated from the documents.")

    indexed_ids = []
    seen_orders = set()

    for chunk in chunks:
        if not isinstance(chunk, dict):
            raise ValueError("An indexed chunk is not an object.")

        chunk_id = chunk.get("chunk_id")
        indexed_ids.append(chunk_id)

        if chunk_id not in expected_by_id:
            raise ValueError(
                f"Indexed chunk does not match current documents: {chunk_id}"
            )

        expected = expected_by_id[chunk_id]

        # Check the content and context, not only the ID.
        for field in (
            "filename",
            "document_title",
            "section_order",
            "heading",
            "text",
            "embedding_text",
            "chunking_version",
        ):
            if chunk.get(field) != expected.get(field):
                raise ValueError(
                    f"Chunk {chunk_id} has mismatched {field}."
                )

        if chunk.get("embedding_model") != EXPECTED_MODEL:
            raise ValueError(f"Unexpected embedding model: {chunk_id}")

        vector = chunk.get("embedding")

        if not isinstance(vector, list) or len(vector) != EXPECTED_DIMENSIONS:
            raise ValueError(f"Invalid embedding dimensions: {chunk_id}")

        if chunk.get("embedding_dimensions") != EXPECTED_DIMENSIONS:
            raise ValueError(f"Invalid dimension metadata: {chunk_id}")

        if any(
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            for value in vector
        ):
            raise ValueError(f"Invalid embedding value: {chunk_id}")

        order_key = (chunk["filename"], chunk["section_order"])

        if order_key in seen_orders:
            raise ValueError(f"Duplicate section order: {order_key}")

        seen_orders.add(order_key)

    if len(indexed_ids) != len(set(indexed_ids)):
        raise ValueError("Duplicate indexed chunk IDs found.")

    if set(indexed_ids) != set(expected_by_id):
        raise ValueError(
            "The current documents and indexed chunks do not match. "
            "Run the consistency check and investigate before importing."
        )

    return documents, chunks


def import_into_workspace(
    database_url: str,
    workspace_id: uuid.UUID,
    documents: list[dict],
    chunks: list[dict],
    dry_run: bool,
) -> None:
    engine = create_engine(database_url)

    try:
        with Session(engine) as session:
            with session.begin():
                workspace = session.get(Workspace, workspace_id)

                if workspace is None:
                    raise ValueError("The selected workspace does not exist.")

                existing = session.scalars(
                    select(Document.filename).where(
                        Document.workspace_id == workspace_id,
                        Document.filename.in_(
                            [document["filename"] for document in documents]
                        ),
                    )
                ).all()

                if existing:
                    raise ValueError(
                        "Import would overwrite existing filenames: "
                        + ", ".join(sorted(existing))
                    )

                if dry_run:
                    print("Dry run: validation passed; no records were written.")
                    return

                ids_by_filename = {}

                for document in documents:
                    document_id = uuid.uuid4()
                    ids_by_filename[document["filename"]] = document_id

                    session.add(
                        Document(
                            id=document_id,
                            workspace_id=workspace_id,
                            filename=document["filename"],
                            title=document["title"],
                            file_type="markdown",
                            storage_location=document["storage_location"],
                            status="ready",
                        )
                    )

                # Insert documents before their chunks.
                session.flush()

                for chunk in chunks:
                    session.add(
                        DocumentChunk(
                            id=uuid.uuid4(),
                            document_id=ids_by_filename[chunk["filename"]],
                            source_chunk_id=chunk["chunk_id"],
                            chunk_order=chunk["section_order"],
                            heading=chunk["heading"],
                            page_number=None,
                            content=chunk["text"],
                            embedding_text=chunk["embedding_text"],
                            embedding=chunk["embedding"],
                            embedding_model=chunk["embedding_model"],
                            chunking_version=chunk["chunking_version"],
                        )
                    )

                session.flush()

        print("Import committed successfully.")

    finally:
        engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Import the existing Markdown index into one workspace."
    )
    parser.add_argument(
        "--workspace-id",
        required=True,
        type=uuid.UUID,
    )
    parser.add_argument(
        "--database",
        required=True,
        choices=["test", "dev"],
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write records. Without this flag, only validate.",
    )
    args = parser.parse_args()

    load_dotenv(BACKEND_DIR / ".env")

    env_name = (
        "TEST_DATABASE_URL"
        if args.database == "test"
        else "DATABASE_URL"
    )

    database_url = os.environ.get(env_name)

    if not database_url:
        raise SystemExit(f"{env_name} is not configured.")

    documents, chunks = prepare_import()

    print(f"Target: {args.database}")
    print(f"Workspace: {args.workspace_id}")
    print(f"Documents: {len(documents)}")
    print(f"Chunks: {len(chunks)}")

    counts = defaultdict(int)
    for chunk in chunks:
        counts[chunk["filename"]] += 1

    for document in documents:
        print(f"  {document['filename']}: {counts[document['filename']]} chunks")

    import_into_workspace(
        database_url=database_url,
        workspace_id=args.workspace_id,
        documents=documents,
        chunks=chunks,
        dry_run=not args.apply,
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())