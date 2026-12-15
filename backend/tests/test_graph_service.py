import uuid

import pytest
from sqlalchemy import func, select

from app.graph_service import save_relation
from app.models import GraphEntity, GraphRelation, GraphRelationSource
from tests.test_auth_workspace_isolation import environment, register, workspace
from tests.test_graph_constraints import add_document_and_chunk


def relationship(con, workspace_id, document_id, chunk_id, **changes):
    values = {
        "workspace_id": workspace_id,
        "document_id": document_id,
        "chunk_id": chunk_id,
        "source_name": "PostgreSQL",
        "source_type": "technology",
        "relation_type": "uses",
        "target_name": "Indexes",
        "target_type": "concept",
        "extraction_version": "test-v1",
    }
    values.update(changes)
    return save_relation(con, **values)


def test_save_is_idempotent_and_normalizes_names(environment):
    owner, _, con, _ = environment
    _, csrf = register(owner)

    workspace_id = uuid.UUID(workspace(owner, csrf, "Graph"))
    document_id, chunk_id = add_document_and_chunk(
        con, workspace_id, "01_graph.md"
    )

    with con.begin_nested():
        first = relationship(con, workspace_id, document_id, chunk_id)
        second = relationship(
            con,
            workspace_id,
            document_id,
            chunk_id,
            source_name="  postgresql  ",
            relation_type="USES",
        )

    assert first["relation_id"] == second["relation_id"]

    assert con.execute(
        select(func.count()).select_from(GraphEntity).where(
            GraphEntity.workspace_id == workspace_id
        )
    ).scalar_one() == 2

    assert con.execute(
        select(func.count()).select_from(GraphRelation).where(
            GraphRelation.workspace_id == workspace_id
        )
    ).scalar_one() == 1

    assert con.execute(
        select(func.count()).select_from(GraphRelationSource).where(
            GraphRelationSource.relation_id == first["relation_id"]
        )
    ).scalar_one() == 1


def test_relationship_can_have_multiple_sources(environment):
    owner, _, con, _ = environment
    _, csrf = register(owner)

    workspace_id = uuid.UUID(workspace(owner, csrf, "Graph"))
    doc_a, chunk_a = add_document_and_chunk(
        con, workspace_id, "01_first.md"
    )
    doc_b, chunk_b = add_document_and_chunk(
        con, workspace_id, "02_second.md"
    )

    with con.begin_nested():
        first = relationship(con, workspace_id, doc_a, chunk_a)
        second = relationship(con, workspace_id, doc_b, chunk_b)

    assert first["relation_id"] == second["relation_id"]

    sources = con.execute(
        select(GraphRelationSource.chunk_id).where(
            GraphRelationSource.relation_id == first["relation_id"]
        )
    ).scalars().all()

    assert set(sources) == {chunk_a, chunk_b}


def test_rejects_source_from_another_workspace(environment):
    owner, other, con, _ = environment
    _, owner_csrf = register(owner)
    _, other_csrf = register(other)

    workspace_a = uuid.UUID(workspace(owner, owner_csrf, "A"))
    workspace_b = uuid.UUID(workspace(other, other_csrf, "B"))

    document_b, chunk_b = add_document_and_chunk(
        con, workspace_b, "01_private.md"
    )

    with pytest.raises(ValueError):
        with con.begin_nested():
            relationship(con, workspace_a, document_b, chunk_b)

    assert con.execute(
        select(func.count()).select_from(GraphEntity).where(
            GraphEntity.workspace_id == workspace_a
        )
    ).scalar_one() == 0