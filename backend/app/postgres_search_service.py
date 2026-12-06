import math
import uuid

from sqlalchemy import select
from sqlalchemy.engine import Connection

from app.embedding_service import EMBEDDING_MODEL, embed_texts
from app.models import Document, DocumentChunk


EMBEDDING_DIMENSIONS = 384


def search_postgres_chunks(
    connection: Connection,
    workspace_id: uuid.UUID,
    query: str,
    model,
    top_k: int = 5,
    document_ids: list[uuid.UUID] | None = None,
) -> list[dict]:
    """Search ready, compatible chunks in one workspace.

    The caller must independently authorize access to the workspace.
    This function filters by workspace but does not authenticate users.
    """
    if not isinstance(workspace_id, uuid.UUID):
        raise ValueError("workspace_id must be a UUID.")

    if not query.strip():
        raise ValueError("Search query cannot be empty.")

    if top_k < 1:
        raise ValueError("top_k must be at least 1.")

    if document_ids is not None:
        if not document_ids:
            raise ValueError("document_ids cannot be empty.")

        if any(not isinstance(value, uuid.UUID) for value in document_ids):
            raise ValueError("Every document ID must be a UUID.")

    query_vector = embed_texts(model, [query])[0]

    if len(query_vector) != EMBEDDING_DIMENSIONS:
        raise ValueError("Query embedding dimension mismatch.")

    if any(
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        for value in query_vector
    ):
        raise ValueError("Query embedding contains an invalid value.")

    if not any(query_vector):
        raise ValueError("Query embedding cannot be a zero vector.")

    distance = DocumentChunk.embedding.cosine_distance(query_vector)

    statement = (
        select(
            DocumentChunk.source_chunk_id,
            Document.id.label("document_id"),
            Document.filename,
            Document.title,
            DocumentChunk.heading,
            DocumentChunk.page_number,
            DocumentChunk.chunk_order,
            DocumentChunk.content,
            distance.label("distance"),
        )
        .join(
            Document,
            DocumentChunk.document_id == Document.id,
        )
        .where(
            Document.workspace_id == workspace_id,
            Document.status == "ready",
            DocumentChunk.embedding_model == EMBEDDING_MODEL,
        )
    )

    if document_ids is not None:
        statement = statement.where(Document.id.in_(document_ids))

    statement = statement.order_by(
        distance,
        DocumentChunk.source_chunk_id,
    ).limit(top_k)

    rows = connection.execute(statement).all()

    return [
        {
            "chunk_id": row.source_chunk_id,
            "document_id": str(row.document_id),
            "filename": row.filename,
            "document_title": row.title,
            "heading": row.heading,
            "page_number": row.page_number,
            "section_order": row.chunk_order,
            "text": row.content,
            "score": 1.0 - float(row.distance),
        }
        for row in rows
    ]