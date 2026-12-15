import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from app.models import (
    Document,
    DocumentChunk,
    GraphEntity,
    GraphEntitySource,
    GraphRelation,
    GraphRelationSource,
)


def _clean(value: str, label: str, max_length: int) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be text.")

    value = " ".join(value.split())

    if not value or len(value) > max_length:
        raise ValueError(f"{label} is empty or too long.")

    return value


def _entity(connection, workspace_id, name, entity_type):
    normalized = name.casefold()

    statement = (
        insert(GraphEntity)
        .values(
            id=uuid.uuid4(),
            workspace_id=workspace_id,
            name=name,
            normalized_name=normalized,
            entity_type=entity_type,
        )
        .on_conflict_do_nothing(
            constraint="uq_graph_entities_workspace_name_type"
        )
        .returning(GraphEntity.id)
    )

    entity_id = connection.execute(statement).scalar_one_or_none()

    if entity_id is None:
        entity_id = connection.execute(
            select(GraphEntity.id).where(
                GraphEntity.workspace_id == workspace_id,
                GraphEntity.normalized_name == normalized,
                GraphEntity.entity_type == entity_type,
            )
        ).scalar_one()

    return entity_id

def lock_graph_workspace(connection, workspace_id):
    """
    Serialize graph writes and document-deletion cleanup for a workspace.

    The lock lasts until the current database transaction ends.
    Callers must already have authorized workspace access.
    """
    if not connection.in_transaction():
        raise ValueError("A database transaction is required.")

    lock_name = f"knowsphere:graph:{workspace_id}"

    connection.execute(
        select(
            func.pg_advisory_xact_lock(
                func.hashtextextended(lock_name, 0)
            )
        )
    )


def cleanup_orphan_graph(connection, workspace_id):
    """
    Remove unsupported relationships and unused entities.

    Call after document/chunk source links have been deleted, while
    holding the workspace graph lock in the same transaction.
    """
    relation_has_source = (
        select(GraphRelationSource.relation_id)
        .where(GraphRelationSource.relation_id == GraphRelation.id)
        .exists()
    )

    connection.execute(
        delete(GraphRelation).where(
            GraphRelation.workspace_id == workspace_id,
            ~relation_has_source,
        )
    )

    entity_has_source = (
        select(GraphEntitySource.entity_id)
        .where(GraphEntitySource.entity_id == GraphEntity.id)
        .exists()
    )

    entity_has_relation = (
        select(GraphRelation.id)
        .where(
            GraphRelation.workspace_id == workspace_id,
            (
                (GraphRelation.source_entity_id == GraphEntity.id)
                | (GraphRelation.target_entity_id == GraphEntity.id)
            ),
        )
        .exists()
    )

    connection.execute(
        delete(GraphEntity).where(
            GraphEntity.workspace_id == workspace_id,
            ~entity_has_source,
            ~entity_has_relation,
        )
    )


def save_relation(
    connection,
    *,
    workspace_id,
    document_id,
    chunk_id,
    source_name,
    source_type,
    relation_type,
    target_name,
    target_type,
    extraction_version,
):
    """
    Save a relationship and its supporting chunk.

    The caller must authorize workspace access and supply a connection
    inside a transaction. Roll back the transaction if this raises.
    """
    source_name = _clean(source_name, "Source name", 200)
    target_name = _clean(target_name, "Target name", 200)
    source_type = _clean(source_type, "Source type", 50).casefold()
    target_type = _clean(target_type, "Target type", 50).casefold()
    relation_type = _clean(relation_type, "Relation type", 80).upper()
    extraction_version = _clean(
        extraction_version, "Extraction version", 100
    )

    if len(source_type) > 50 or len(target_type) > 50:
        raise ValueError("Entity type is too long after normalization.")

    if len(relation_type) > 80:
        raise ValueError("Relation type is too long after normalization.")

    lock_graph_workspace(connection, workspace_id)
    # Check the document and chunk before creating any graph records.
    valid_source = connection.execute(
        select(DocumentChunk.id)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            Document.workspace_id == workspace_id,
            Document.id == document_id,
            DocumentChunk.id == chunk_id,
            Document.status == "ready",
        )
    ).scalar_one_or_none()

    if valid_source is None:
        raise ValueError("Source chunk is unavailable in this workspace.")

    # Create entities in a consistent order.
    keys = {
        (source_name.casefold(), source_type): (source_name, source_type),
        (target_name.casefold(), target_type): (target_name, target_type),
    }

    entities = {}
    for key in sorted(keys):
        name, entity_type = keys[key]
        entities[key] = _entity(
            connection, workspace_id, name, entity_type
        )

    source_id = entities[(source_name.casefold(), source_type)]
    target_id = entities[(target_name.casefold(), target_type)]

    statement = (
        insert(GraphRelation)
        .values(
            id=uuid.uuid4(),
            workspace_id=workspace_id,
            source_entity_id=source_id,
            target_entity_id=target_id,
            relation_type=relation_type,
        )
        .on_conflict_do_nothing(
            constraint="uq_graph_relations_workspace_edge"
        )
        .returning(GraphRelation.id)
    )

    relation_id = connection.execute(statement).scalar_one_or_none()

    if relation_id is None:
        relation_id = connection.execute(
            select(GraphRelation.id).where(
                GraphRelation.workspace_id == workspace_id,
                GraphRelation.source_entity_id == source_id,
                GraphRelation.target_entity_id == target_id,
                GraphRelation.relation_type == relation_type,
            )
        ).scalar_one()

    for entity_id in {source_id, target_id}:
        connection.execute(
            insert(GraphEntitySource)
            .values(
                entity_id=entity_id,
                workspace_id=workspace_id,
                document_id=document_id,
                chunk_id=chunk_id,
                extraction_version=extraction_version,
            )
            .on_conflict_do_nothing(
                index_elements=["entity_id", "chunk_id"]
            )
        )

    connection.execute(
        insert(GraphRelationSource)
        .values(
            relation_id=relation_id,
            workspace_id=workspace_id,
            document_id=document_id,
            chunk_id=chunk_id,
            extraction_version=extraction_version,
        )
        .on_conflict_do_nothing(
            index_elements=["relation_id", "chunk_id"]
        )
    )

    return {
        "source_entity_id": source_id,
        "target_entity_id": target_id,
        "relation_id": relation_id,
    }