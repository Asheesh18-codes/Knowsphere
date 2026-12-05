import argparse
import os
import uuid
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url

from app.embedding_service import embed_texts, load_embedding_model
from app.models import Document, DocumentChunk
from app.search_service import load_embedded_chunks, search_chunks


BACKEND_DIR = Path(__file__).resolve().parent
WORKSPACE_ID = uuid.UUID("44444444-4444-4444-8444-444444444444")


class FixedVectors:
    """Return the query vector already calculated for this comparison."""

    def __init__(self, vector):
        self.vector = vector

    def tolist(self):
        return [self.vector]


class FixedQueryModel:
    """Let the existing JSON search reuse the same query embedding."""

    def __init__(self, vector):
        self.vector = vector

    def encode(
        self,
        texts,
        *,
        normalize_embeddings,
        show_progress_bar,
    ):
        if len(texts) != 1:
            raise ValueError("Expected exactly one query.")

        return FixedVectors(self.vector)


def get_database_results(engine, query_vector, top_k):
    """Search ready documents in the chosen development workspace."""
    distance = DocumentChunk.embedding.cosine_distance(query_vector)

    statement = (
        select(
            DocumentChunk.source_chunk_id,
            Document.filename,
            DocumentChunk.heading,
            distance.label("distance"),
        )
        .join(
            Document,
            DocumentChunk.document_id == Document.id,
        )
        .where(
            Document.workspace_id == WORKSPACE_ID,
            Document.status == "ready",
        )
        .order_by(distance, DocumentChunk.source_chunk_id)
        .limit(top_k)
    )

    with engine.connect() as connection:
        rows = connection.execute(statement).all()

    return [
        {
            "chunk_id": row.source_chunk_id,
            "filename": row.filename,
            "heading": row.heading,
            "score": 1.0 - float(row.distance),
        }
        for row in rows
    ]


def print_results(title, results):
    print(f"\n{title}")

    for rank, result in enumerate(results, start=1):
        print(
            f"{rank}. {result['filename']} — "
            f"{result['heading']} "
            f"(similarity: {result['score']:.6f})"
        )
        print(f"   Chunk ID: {result['chunk_id']}")


def main():
    parser = argparse.ArgumentParser(
        description="Compare JSON and PostgreSQL vector search."
    )
    parser.add_argument("query")
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()

    if not args.query.strip():
        parser.error("The query cannot be empty.")

    if args.top_k < 1:
        parser.error("--top-k must be at least 1.")

    load_dotenv(BACKEND_DIR / ".env")
    url_text = os.environ.get("DATABASE_URL")

    if not url_text:
        raise SystemExit("DATABASE_URL is not configured.")

    url = make_url(url_text)

    if url.database != "knowsphere_dev":
        raise SystemExit("DATABASE_URL must point to knowsphere_dev.")

    chunks = load_embedded_chunks()

    print("Loading embedding model...")
    model = load_embedding_model()

    print("Embedding the query once...")
    query_vector = embed_texts(model, [args.query])[0]

    # This calls the existing JSON search implementation with a model
    # that returns the already-computed vector.
    json_results = search_chunks(
        args.query,
        FixedQueryModel(query_vector),
        chunks,
        top_k=args.top_k,
    )

    engine = create_engine(url)

    try:
        database_results = get_database_results(
            engine,
            query_vector,
            args.top_k,
        )
    finally:
        engine.dispose()

    print_results("JSON SEMANTIC SEARCH", json_results)
    print_results("POSTGRESQL VECTOR SEARCH", database_results)

    json_ids = [result["chunk_id"] for result in json_results]
    database_ids = [result["chunk_id"] for result in database_results]

    print("\nCOMPARISON")
    print(f"Same results in the same order: {json_ids == database_ids}")
    print(f"Shared top-k chunks: {len(set(json_ids) & set(database_ids))}")
    print(f"JSON results: {len(json_ids)}")
    print(f"PostgreSQL results: {len(database_ids)}")


if __name__ == "__main__":
    main()