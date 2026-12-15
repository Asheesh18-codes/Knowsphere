import uuid

import pytest
from sqlalchemy import select

import app.postgres_document_service as documents
from app.models import Document, GraphEntity, GraphRelation, GraphRelationSource
from tests.test_auth_workspace_isolation import environment, register, workspace
from tests.test_graph_constraints import add_document_and_chunk
from tests.test_graph_service import relationship


def setup_two_sources(environment):
    owner, _, con, _ = environment
    _, csrf = register(owner)
    workspace_id = uuid.UUID(workspace(owner, csrf, "Cleanup"))

    doc_a, chunk_a = add_document_and_chunk(
        con, workspace_id, "01_first.md"
    )
    doc_b, chunk_b = add_document_and_chunk(
        con, workspace_id, "02_second.md"
    )

    first = relationship(con, workspace_id, doc_a, chunk_a)
    second = relationship(con, workspace_id, doc_b, chunk_b)

    assert first["relation_id"] == second["relation_id"]

    headers = {
        "X-CSRF-Token": csrf,
        "X-Workspace-ID": str(workspace_id),
    }

    return owner, con, workspace_id, headers, first, chunk_a, chunk_b


def test_delete_preserves_then_removes_graph(environment):
    owner, con, workspace_id, headers, graph, chunk_a, chunk_b = (
        setup_two_sources(environment)
    )

    first_delete = owner.delete("/documents/01_first.md", headers=headers)
    assert first_delete.status_code == 200, first_delete.text

    remaining = con.execute(
        select(GraphRelationSource.chunk_id).where(
            GraphRelationSource.relation_id == graph["relation_id"]
        )
    ).scalars().all()

    assert remaining == [chunk_b]
    assert con.execute(
        select(GraphRelation.id).where(
            GraphRelation.id == graph["relation_id"]
        )
    ).first() is not None

    second_delete = owner.delete("/documents/02_second.md", headers=headers)
    assert second_delete.status_code == 200, second_delete.text

    assert con.execute(
        select(GraphRelation.id).where(
            GraphRelation.id == graph["relation_id"]
        )
    ).first() is None

    remaining_entities = con.execute(
        select(GraphEntity.id).where(
            GraphEntity.workspace_id == workspace_id
        )
    ).scalars().all()

    assert remaining_entities == []


def test_cleanup_failure_rolls_back_document_deletion(
    environment, monkeypatch
):
    owner, con, workspace_id, headers, graph, chunk_a, _ = (
        setup_two_sources(environment)
    )

    def fail_cleanup(connection, workspace_id):
        raise RuntimeError("Simulated cleanup failure")

    monkeypatch.setattr(documents, "cleanup_orphan_graph", fail_cleanup)

    with pytest.raises(RuntimeError, match="Simulated cleanup failure"):
        owner.delete("/documents/01_first.md", headers=headers)

    # Both the document and its graph source must still exist.
    assert con.execute(
        select(Document.id).where(
            Document.workspace_id == workspace_id,
            Document.filename == "01_first.md",
        )
    ).first() is not None

    assert con.execute(
        select(GraphRelationSource.chunk_id).where(
            GraphRelationSource.relation_id == graph["relation_id"],
            GraphRelationSource.chunk_id == chunk_a,
        )
    ).first() is not None