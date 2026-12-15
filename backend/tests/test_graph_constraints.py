import uuid

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.models import (
    Document,
    DocumentChunk,
    GraphEntity,
    GraphRelation,
    GraphRelationSource,
)
from tests.test_auth_workspace_isolation import environment, register, workspace


def add_document_and_chunk(con, workspace_id, filename):
    document_id = uuid.uuid4()
    chunk_id = uuid.uuid4()

    con.execute(
        Document.__table__.insert().values(
            id=document_id,
            workspace_id=workspace_id,
            filename=filename,
            title="Test document",
            file_type="markdown",
            storage_location="database",
            source_content="Test passage.",
            status="ready",
        )
    )

    con.execute(
        DocumentChunk.__table__.insert().values(
            id=chunk_id,
            document_id=document_id,
            source_chunk_id=str(chunk_id),
            chunk_order=1,
            heading="Test",
            content="Test passage.",
            embedding_text="Test passage.",
            embedding=[1.0] + [0.0] * 383,
            embedding_model="sentence-transformers/all-MiniLM-L6-v2",
            chunking_version="test",
        )
    )

    return document_id, chunk_id


def add_entity(con, workspace_id, name):
    entity_id = uuid.uuid4()

    con.execute(
        GraphEntity.__table__.insert().values(
            id=entity_id,
            workspace_id=workspace_id,
            name=name,
            normalized_name=name.lower(),
            entity_type="concept",
        )
    )

    return entity_id


def test_graph_sources_and_relationships_stay_in_workspace(environment):
    owner, other, con, _ = environment

    _, owner_csrf = register(owner)
    _, other_csrf = register(other)

    workspace_a = uuid.UUID(workspace(owner, owner_csrf, "A"))
    workspace_b = uuid.UUID(workspace(other, other_csrf, "B"))

    entity_a = add_entity(con, workspace_a, "PostgreSQL")
    entity_b = add_entity(con, workspace_b, "Private concept")

    document_b, chunk_b = add_document_and_chunk(
        con, workspace_b, "01_private.md"
    )

    # A relationship cannot join entities from different workspaces.
    with pytest.raises(IntegrityError):
        with con.begin_nested():
            con.execute(
                GraphRelation.__table__.insert().values(
                    id=uuid.uuid4(),
                    workspace_id=workspace_a,
                    source_entity_id=entity_a,
                    target_entity_id=entity_b,
                    relation_type="USES",
                )
            )

    entity_a2 = add_entity(con, workspace_a, "Indexes")
    relation_id = uuid.uuid4()

    con.execute(
        GraphRelation.__table__.insert().values(
            id=relation_id,
            workspace_id=workspace_a,
            source_entity_id=entity_a,
            target_entity_id=entity_a2,
            relation_type="USES",
        )
    )

    # A relationship in A cannot cite a document and chunk from B.
    with pytest.raises(IntegrityError):
        with con.begin_nested():
            con.execute(
                GraphRelationSource.__table__.insert().values(
                    relation_id=relation_id,
                    workspace_id=workspace_a,
                    document_id=document_b,
                    chunk_id=chunk_b,
                    extraction_version="test-v1",
                )
            )


def test_deleting_chunk_removes_only_its_graph_source(environment):
    owner, _, con, _ = environment

    _, csrf = register(owner)
    workspace_id = uuid.UUID(workspace(owner, csrf, "Sources"))

    source_entity = add_entity(con, workspace_id, "PostgreSQL")
    target_entity = add_entity(con, workspace_id, "Indexes")

    relation_id = uuid.uuid4()
    con.execute(
        GraphRelation.__table__.insert().values(
            id=relation_id,
            workspace_id=workspace_id,
            source_entity_id=source_entity,
            target_entity_id=target_entity,
            relation_type="USES",
        )
    )

    doc_a, chunk_a = add_document_and_chunk(
        con, workspace_id, "01_first.md"
    )
    doc_b, chunk_b = add_document_and_chunk(
        con, workspace_id, "02_second.md"
    )

    for document_id, chunk_id in [(doc_a, chunk_a), (doc_b, chunk_b)]:
        con.execute(
            GraphRelationSource.__table__.insert().values(
                relation_id=relation_id,
                workspace_id=workspace_id,
                document_id=document_id,
                chunk_id=chunk_id,
                extraction_version="test-v1",
            )
        )

    con.execute(delete(DocumentChunk).where(DocumentChunk.id == chunk_a))

    remaining = con.execute(
        select(GraphRelationSource.chunk_id).where(
            GraphRelationSource.relation_id == relation_id
        )
    ).scalars().all()

    assert remaining == [chunk_b]
    assert con.execute(
        select(GraphRelation.id).where(GraphRelation.id == relation_id)
    ).scalar_one() == relation_id

def test_duplicate_relationship_is_rejected(environment):
    owner, _, con, _ = environment

    _, csrf = register(owner)
    workspace_id = uuid.UUID(workspace(owner, csrf, "Duplicates"))

    source = add_entity(con, workspace_id, "PostgreSQL")
    target = add_entity(con, workspace_id, "Indexes")

    values = {
        "workspace_id": workspace_id,
        "source_entity_id": source,
        "target_entity_id": target,
        "relation_type": "USES",
    }

    con.execute(
        GraphRelation.__table__.insert().values(id=uuid.uuid4(), **values)
    )

    with pytest.raises(IntegrityError):
        with con.begin_nested():
            con.execute(
                GraphRelation.__table__.insert().values(
                    id=uuid.uuid4(), **values
                )
            )


def test_entity_cannot_cite_another_workspaces_chunk(environment):
    from app.models import GraphEntitySource

    owner, other, con, _ = environment

    _, owner_csrf = register(owner)
    _, other_csrf = register(other)

    workspace_a = uuid.UUID(workspace(owner, owner_csrf, "A"))
    workspace_b = uuid.UUID(workspace(other, other_csrf, "B"))

    entity_a = add_entity(con, workspace_a, "PostgreSQL")
    document_b, chunk_b = add_document_and_chunk(
        con, workspace_b, "01_private.md"
    )

    with pytest.raises(IntegrityError):
        with con.begin_nested():
            con.execute(
                GraphEntitySource.__table__.insert().values(
                    entity_id=entity_a,
                    workspace_id=workspace_a,
                    document_id=document_b,
                    chunk_id=chunk_b,
                    extraction_version="test-v1",
                )
            )