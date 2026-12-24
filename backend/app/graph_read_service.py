from sqlalchemy import select

from app.graph_service import lock_graph_workspace
from app.models import (
    Document,
    DocumentChunk,
    GraphEntity,
    GraphEntitySource,
    GraphRelation,
    GraphRelationSource,
)


def _sources(connection, workspace_id, source_table, owner_column):
    rows = connection.execute(
        select(
            owner_column.label("owner_id"),
            Document.id.label("document_id"),
            Document.filename,
            DocumentChunk.id.label("chunk_id"),
            DocumentChunk.source_chunk_id.label("source_chunk_id"),
            DocumentChunk.heading,
            DocumentChunk.page_number,
            DocumentChunk.content,
        )
        .select_from(source_table)
        .join(Document, Document.id == source_table.document_id)
        .join(DocumentChunk, DocumentChunk.id == source_table.chunk_id)
        .where(source_table.workspace_id == workspace_id)
        .order_by(Document.filename, DocumentChunk.chunk_order)
    ).all()

    grouped = {}

    for row in rows:
        grouped.setdefault(row.owner_id, []).append({
            "document_id": str(row.document_id),
            "filename": row.filename,
            "chunk_id": str(row.chunk_id),
            "source_chunk_id": row.source_chunk_id,
            "heading": row.heading,
            "page_number": row.page_number,
            "text": row.content,
        })

    return grouped


def read_graph(engine, workspace_id):
    """
    Read a source-linked graph.

    The caller must authorize workspace access. For API requests, pass
    an OwnedWorkspaceEngine rather than an unrestricted engine.
    """
    with engine.begin() as connection:
        # Graph writers and document cleanup use the same lock.
        # This keeps these reads consistent with those operations.
        lock_graph_workspace(connection, workspace_id)

        entity_sources = _sources(
            connection,
            workspace_id,
            GraphEntitySource,
            GraphEntitySource.entity_id,
        )

        relation_sources = _sources(
            connection,
            workspace_id,
            GraphRelationSource,
            GraphRelationSource.relation_id,
        )

        entity_rows = connection.execute(
            select(
                GraphEntity.id,
                GraphEntity.name,
                GraphEntity.entity_type,
            )
            .where(GraphEntity.workspace_id == workspace_id)
            .order_by(GraphEntity.name, GraphEntity.id)
        ).all()

        relation_rows = connection.execute(
            select(
                GraphRelation.id,
                GraphRelation.source_entity_id,
                GraphRelation.target_entity_id,
                GraphRelation.relation_type,
            )
            .where(GraphRelation.workspace_id == workspace_id)
            .order_by(GraphRelation.id)
        ).all()

        nodes = [
            {
                "id": str(row.id),
                "name": row.name,
                "type": row.entity_type,
                "sources": entity_sources[row.id],
            }
            for row in entity_rows
            if row.id in entity_sources
        ]

        visible_node_ids = {node["id"] for node in nodes}

        edges = [
            {
                "id": str(row.id),
                "source": str(row.source_entity_id),
                "target": str(row.target_entity_id),
                "type": row.relation_type,
                "sources": relation_sources[row.id],
            }
            for row in relation_rows
            if (
                row.id in relation_sources
                and str(row.source_entity_id) in visible_node_ids
                and str(row.target_entity_id) in visible_node_ids
            )
        ]

    return {"nodes": nodes, "edges": edges}