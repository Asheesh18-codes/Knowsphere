import uuid

from app.models import GraphEntity
from tests.test_auth_workspace_isolation import (
    environment,
    register,
    workspace,
)
from tests.test_graph_constraints import add_document_and_chunk
from tests.test_graph_service import relationship


def test_graph_returns_sources_only_to_workspace_owner(environment):
    owner, other, con, _ = environment

    _, owner_csrf = register(owner)
    _, other_csrf = register(other)

    workspace_a = uuid.UUID(workspace(owner, owner_csrf, "A"))
    workspace_b = uuid.UUID(workspace(other, other_csrf, "B"))

    document_id, chunk_id = add_document_and_chunk(
        con, workspace_a, "01_graph.md"
    )

    graph = relationship(con, workspace_a, document_id, chunk_id)

    # This unsupported entity should not appear in the response.
    con.execute(
        GraphEntity.__table__.insert().values(
            id=uuid.uuid4(),
            workspace_id=workspace_a,
            name="Unsupported",
            normalized_name="unsupported",
            entity_type="concept",
        )
    )

    response = owner.get(
        "/graph",
        headers={"X-Workspace-ID": str(workspace_a)},
    )

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"

    body = response.json()

    assert {node["name"] for node in body["nodes"]} == {
        "PostgreSQL",
        "Indexes",
    }

    assert len(body["edges"]) == 1
    edge = body["edges"][0]

    assert edge["id"] == str(graph["relation_id"])
    assert edge["type"] == "USES"
    assert edge["sources"][0]["filename"] == "01_graph.md"
    assert edge["sources"][0]["chunk_id"] == str(chunk_id)
    assert edge["sources"][0]["text"] == "Test passage."

    # Another user cannot select workspace A.
    denied = other.get(
        "/graph",
        headers={"X-Workspace-ID": str(workspace_a)},
    )
    assert denied.status_code == 404

    # Their own workspace has no graph data.
    empty = other.get(
        "/graph",
        headers={"X-Workspace-ID": str(workspace_b)},
    )
    assert empty.status_code == 200
    assert empty.json() == {"nodes": [], "edges": []}


def test_graph_requires_authentication(environment):
    owner, _, _, _ = environment

    response = owner.get(
        "/graph",
        headers={"X-Workspace-ID": str(uuid.uuid4())},
    )

    assert response.status_code == 401