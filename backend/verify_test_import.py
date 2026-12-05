import json
import os
import uuid
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url

from app.models import Document, DocumentChunk


BACKEND_DIR = Path(__file__).resolve().parent
WORKSPACE_ID = uuid.UUID("22222222-2222-4222-8222-222222222222")

load_dotenv(BACKEND_DIR / ".env")

url = make_url(os.environ["TEST_DATABASE_URL"])

if url.database != "knowsphere_test":
    raise SystemExit("TEST_DATABASE_URL must point to knowsphere_test.")

source = json.loads(
    (BACKEND_DIR / "data" / "embedded_chunks.json").read_text(
        encoding="utf-8"
    )
)

source_by_id = {chunk["chunk_id"]: chunk for chunk in source}

if len(source_by_id) != len(source):
    raise SystemExit("Duplicate chunk IDs found in the JSON index.")

engine = create_engine(url)

try:
    with engine.connect() as connection:
        rows = connection.execute(
            select(
                DocumentChunk.source_chunk_id,
                DocumentChunk.embedding,
                DocumentChunk.content,
                DocumentChunk.embedding_text,
                DocumentChunk.embedding_model,
                DocumentChunk.chunking_version,
                Document.filename,
            )
            .join(Document, DocumentChunk.document_id == Document.id)
            .where(Document.workspace_id == WORKSPACE_ID)
        ).all()
finally:
    engine.dispose()

database_by_id = {row.source_chunk_id: row for row in rows}

if len(database_by_id) != len(rows):
    raise SystemExit("Duplicate source chunk IDs found in the database.")

missing = set(source_by_id) - set(database_by_id)
extra = set(database_by_id) - set(source_by_id)

mismatches = []

for chunk_id in set(source_by_id) & set(database_by_id):
    original = source_by_id[chunk_id]
    stored = database_by_id[chunk_id]

    if (
        stored.filename != original["filename"]
        or stored.content != original["text"]
        or stored.embedding_text != original["embedding_text"]
        or stored.embedding_model != original["embedding_model"]
        or stored.chunking_version != original["chunking_version"]
    ):
        mismatches.append(f"{chunk_id}: metadata or text")
        continue

    # pgvector stores single-precision values, so compare with a tolerance.
    if len(stored.embedding) != len(original["embedding"]) or any(
        abs(float(a) - float(b)) > 1e-6
        for a, b in zip(stored.embedding, original["embedding"])
    ):
        mismatches.append(f"{chunk_id}: embedding")

print(f"JSON chunks: {len(source)}")
print(f"Database chunks: {len(rows)}")
print(f"Missing IDs: {len(missing)}")
print(f"Extra IDs: {len(extra)}")
print(f"Mismatches: {len(mismatches)}")

if missing or extra or mismatches:
    raise SystemExit("Verification failed.")

print("Verification passed.")