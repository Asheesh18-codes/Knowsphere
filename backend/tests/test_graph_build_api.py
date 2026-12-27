import uuid

import app.graph_review_service as graph_review
from tests.test_auth_workspace_isolation import environment, register, workspace
from tests.test_graph_constraints import add_document_and_chunk


def test_graph_build_api_requires_authentication(environment):
    client, _, _, _ = environment

    response = client.post(
        "/graph/build/chunk",
        headers={"X-Workspace-ID": str(uuid.uuid4())},
        json={
            "document_id": str(uuid.uuid4()),
            "chunk_id": str(uuid.uuid4()),
        },
    )

    assert response.status_code == 401


def test_graph_build_api_checks_csrf_and_workspace(
    environment, monkeypatch
):
    owner, other, connection, _ = environment

    _, owner_csrf = register(owner)
    _, other_csrf = register(other)

    owner_workspace = workspace(owner, owner_csrf, "Owner")
    other_workspace = workspace(other, other_csrf, "Other")

    document_id, chunk_id = add_document_and_chunk(
        connection, owner_workspace, "01_notes.md"
    )

    payload = {
        "document_id": str(document_id),
        "chunk_id": str(chunk_id),
    }

    def fake_extract(client, text):
        assert text == "Test passage."
        return []

    monkeypatch.setattr(graph_review, "extract_relationships", fake_extract)

    import app.main as main

    monkeypatch.setattr(main, "get_groq_client", lambda: object())

    no_csrf = owner.post(
        "/graph/build/chunk",
        headers={"X-Workspace-ID": owner_workspace},
        json=payload,
    )
    assert no_csrf.status_code == 403

    other_user = other.post(
        "/graph/build/chunk",
        headers={
            "X-Workspace-ID": owner_workspace,
            "X-CSRF-Token": other_csrf,
        },
        json=payload,
    )
    assert other_user.status_code == 404

    wrong_workspace = other.post(
        "/graph/build/chunk",
        headers={
            "X-Workspace-ID": other_workspace,
            "X-CSRF-Token": other_csrf,
        },
        json=payload,
    )
    assert wrong_workspace.status_code == 409

    success = owner.post(
        "/graph/build/chunk",
        headers={
            "X-Workspace-ID": owner_workspace,
            "X-CSRF-Token": owner_csrf,
        },
        json=payload,
    )
    assert success.status_code == 200, success.text
    assert success.json()["relationships_extracted"] == 0
