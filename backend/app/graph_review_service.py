"""Reviewable, workspace-scoped extraction from existing documents."""

import hashlib
import json
import uuid

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from app.graph_extraction import EXTRACTION_VERSION, extract_relationships
from app.graph_service import lock_graph_workspace, save_relation
from app.models import Document, DocumentChunk, GraphCandidate


class SourceUnavailable(ValueError):
    pass


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def document_passages(engine, workspace_id, filename):
    with engine.connect() as connection:
        document = connection.execute(
            select(Document.id, Document.filename).where(
                Document.workspace_id == workspace_id,
                Document.filename == filename,
                Document.status == "ready",
            )
        ).first()

        if document is None:
            raise SourceUnavailable("Document not found or not ready.")

        chunks = connection.execute(
            select(
                DocumentChunk.id,
                DocumentChunk.chunk_order,
                DocumentChunk.heading,
                DocumentChunk.page_number,
            )
            .where(DocumentChunk.document_id == document.id)
            .order_by(DocumentChunk.chunk_order)
        ).all()

        return {
            "document_id": str(document.id),
            "filename": document.filename,
            "passages": [
                {
                    "id": str(chunk.id),
                    "order": chunk.chunk_order,
                    "heading": chunk.heading,
                    "page_number": chunk.page_number,
                }
                for chunk in chunks
            ],
        }


def _source(connection, workspace_id, document_id, chunk_id, lock=False):
    query = (
        select(DocumentChunk.content)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            Document.workspace_id == workspace_id,
            Document.id == document_id,
            Document.status == "ready",
            DocumentChunk.id == chunk_id,
        )
    )

    if lock:
        query = query.with_for_update(read=True, of=(Document, DocumentChunk))

    content = connection.execute(query).scalar_one_or_none()
    if content is None:
        raise SourceUnavailable("Source is no longer available.")

    return content


def extract_candidates(engine, workspace_id, document_id, chunk_id, client):
    with engine.connect() as connection:
        text = _source(connection, workspace_id, document_id, chunk_id)

    candidates = extract_relationships(client, text)

    with engine.begin() as connection:
        lock_graph_workspace(connection, workspace_id)

        current_text = _source(
            connection, workspace_id, document_id, chunk_id, lock=True
        )
        if current_text != text:
            raise SourceUnavailable("Source changed during extraction.")

        inserted = 0
        for candidate in candidates:
            fingerprint = digest(
                json.dumps(candidate, ensure_ascii=False, sort_keys=True)
            )
            statement = insert(GraphCandidate).values(
                id=uuid.uuid4(),
                workspace_id=workspace_id,
                document_id=document_id,
                chunk_id=chunk_id,
                source_digest=digest(text),
                candidate_digest=fingerprint,
                relationship=candidate,
                extraction_version=EXTRACTION_VERSION,
            )
            statement = statement.on_conflict_do_nothing(
                constraint="uq_graph_candidate_content"
            ).returning(GraphCandidate.id)

            inserted += connection.execute(statement).scalar_one_or_none() is not None

        return {"extracted": len(candidates), "new_candidates": inserted}


def list_candidates(engine, workspace_id, document_id):
    with engine.connect() as connection:
        document_exists = connection.execute(
            select(Document.id).where(
                Document.workspace_id == workspace_id,
                Document.id == document_id,
            )
        ).scalar_one_or_none()

        if document_exists is None:
            raise SourceUnavailable("Document not found.")

        rows = connection.execute(
            select(
                GraphCandidate,
                DocumentChunk.heading,
                DocumentChunk.page_number,
                DocumentChunk.content,
            )
            .join(DocumentChunk, GraphCandidate.chunk_id == DocumentChunk.id)
            .where(
                GraphCandidate.workspace_id == workspace_id,
                GraphCandidate.document_id == document_id,
                GraphCandidate.status == "pending",
            )
            .order_by(GraphCandidate.created_at, GraphCandidate.id)
        ).mappings().all()

        return {
            "candidates": [
                {
                    "id": str(row["id"]),
                    "chunk_id": str(row["chunk_id"]),
                    "relationship": row["relationship"],
                    "heading": row["heading"],
                    "page_number": row["page_number"],
                    "passage": row["content"],
                    "stale": digest(row["content"]) != row["source_digest"],
                }
                for row in rows
            ]
        }


def decide_candidate(engine, workspace_id, candidate_id, decision):
    with engine.begin() as connection:
        lock_graph_workspace(connection, workspace_id)

        candidate = connection.execute(
            select(GraphCandidate)
            .where(
                GraphCandidate.workspace_id == workspace_id,
                GraphCandidate.id == candidate_id,
            )
            .with_for_update()
        ).mappings().first()

        if candidate is None:
            raise SourceUnavailable("Candidate not found.")
        if candidate["status"] == decision:
            return {"status": decision}
        if candidate["status"] != "pending":
            raise SourceUnavailable("Candidate has already been reviewed.")

        text = _source(
            connection,
            workspace_id,
            candidate["document_id"],
            candidate["chunk_id"],
            lock=True,
        )

        if decision == "approved":
            if digest(text) != candidate["source_digest"]:
                raise SourceUnavailable("Source changed; extract it again.")

            relationship = candidate["relationship"]
            save_relation(
                connection,
                workspace_id=workspace_id,
                document_id=candidate["document_id"],
                chunk_id=candidate["chunk_id"],
                source_name=relationship["source_name"],
                source_type=relationship["source_type"],
                target_name=relationship["target_name"],
                target_type=relationship["target_type"],
                relation_type=relationship["relation_type"],
                extraction_version=candidate["extraction_version"],
            )

        connection.execute(
            update(GraphCandidate)
            .where(GraphCandidate.id == candidate_id)
            .values(status=decision)
        )
        return {"status": decision}
