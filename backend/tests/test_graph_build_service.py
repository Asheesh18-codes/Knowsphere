import uuid

import pytest
from sqlalchemy import func, select, update

import app.graph_build_service as graph_build
from app.models import (
    DocumentChunk,
    GraphEntity,
    GraphRelation,
    GraphRelationSource,
)
from tests.test_auth_workspace_isolation import environment, register, workspace
from tests.test_graph_constraints import add_document_and_chunk


def fake_relationships(client, text):
    assert text == "Test passage."

    return [
        {
            "source_name": "PostgreSQL",
            "source_type": "technology",
            "relation_type": "USES",
            "target_name": "Indexes",
            "target_type": "concept",
            "evidence": "Test passage.",
        }
    ]


def test_build_saves_source_linked_graph_and_is_repeatable(
    environment, monkeypatch
):
    owner, _, connection, _ = environment
    _, csrf = register(owner)

    workspace_id = uuid.UUID(workspace(owner, csrf, "Graph test"))
    document_id, chunk_id = add_document_and_chunk(
        connection, workspace_id, "01_notes.md"
    )

    monkeypatch.setattr(
        graph_build, "extract_relationships", fake_relationships
    )

    # Reuse the test fixture's transaction-bound engine.
    import app.main as main

    engine = main.get_database_engine()

    first = graph_build.build_graph_for_chunk(
        engine, workspace_id, document_id, chunk_id, object()
    )

    second = graph_build.build_graph_for_chunk(
        engine, workspace_id, document_id, chunk_id, object()
    )

    assert first["relationships_extracted"] == 1
    assert second["relationships_extracted"] == 1

    entity_count = connection.execute(
        select(func.count())
        .select_from(GraphEntity)
        .where(GraphEntity.workspace_id == workspace_id)
    ).scalar_one()

    relation_count = connection.execute(
        select(func.count())
        .select_from(GraphRelation)
        .where(GraphRelation.workspace_id == workspace_id)
    ).scalar_one()

    source_count = connection.execute(
        select(func.count())
        .select_from(GraphRelationSource)
        .where(GraphRelationSource.workspace_id == workspace_id)
    ).scalar_one()

    assert entity_count == 2
    assert relation_count == 1
    assert source_count == 1


def test_build_rejects_a_passage_from_another_workspace(
    environment, monkeypatch
):
    owner, other, connection, _ = environment
    _, owner_csrf = register(owner)
    _, other_csrf = register(other)

    owner_workspace = uuid.UUID(workspace(owner, owner_csrf, "Owner"))
    other_workspace = uuid.UUID(workspace(other, other_csrf, "Other"))

    document_id, chunk_id = add_document_and_chunk(
        connection, other_workspace, "01_other.md"
    )

    def must_not_extract(client, text):
        raise AssertionError("Unauthorized passage reached the extractor.")

    monkeypatch.setattr(
        graph_build, "extract_relationships", must_not_extract
    )

    import app.main as main

    with pytest.raises(ValueError, match="unavailable"):
        graph_build.build_graph_for_chunk(
            main.get_database_engine(),
            owner_workspace,
            document_id,
            chunk_id,
            object(),
        )

def test_extraction_failure_does_not_write_graph(environment, monkeypatch):
    owner, _, connection, _ = environment
    _, csrf = register(owner)

    workspace_id = uuid.UUID(workspace(owner, csrf, "Extraction failure"))
    document_id, chunk_id = add_document_and_chunk(
        connection, workspace_id, "01_notes.md"
    )

    def failing_extractor(client, text):
        raise RuntimeError("Extraction failed")

    monkeypatch.setattr(
        graph_build, "extract_relationships", failing_extractor
    )

    import app.main as main

    with pytest.raises(RuntimeError, match="Extraction failed"):
        graph_build.build_graph_for_chunk(
            main.get_database_engine(),
            workspace_id,
            document_id,
            chunk_id,
            object(),
        )

    count = connection.execute(
        select(func.count())
        .select_from(GraphRelation)
        .where(GraphRelation.workspace_id == workspace_id)
    ).scalar_one()

    assert count == 0


def test_source_changed_during_extraction_is_not_saved(
    environment, monkeypatch
):
    owner, _, connection, _ = environment
    _, csrf = register(owner)

    workspace_id = uuid.UUID(workspace(owner, csrf, "Changed source"))
    document_id, chunk_id = add_document_and_chunk(
        connection, workspace_id, "01_notes.md"
    )

    def change_source_during_extraction(client, text):
        connection.execute(
            update(DocumentChunk)
            .where(DocumentChunk.id == chunk_id)
            .values(content="Changed passage.")
        )

        return fake_relationships(client, text)

    monkeypatch.setattr(
        graph_build,
        "extract_relationships",
        change_source_during_extraction,
    )

    import app.main as main

    with pytest.raises(ValueError, match="changed during extraction"):
        graph_build.build_graph_for_chunk(
            main.get_database_engine(),
            workspace_id,
            document_id,
            chunk_id,
            object(),
        )

    count = connection.execute(
        select(func.count())
        .select_from(GraphRelation)
        .where(GraphRelation.workspace_id == workspace_id)
    ).scalar_one()

    assert count == 0