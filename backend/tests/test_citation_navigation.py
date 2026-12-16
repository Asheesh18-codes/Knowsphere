import uuid

from sqlalchemy import delete, update

from app.models import Document, DocumentChunk
from tests.test_auth_workspace_isolation import environment, register, workspace
from tests.test_graph_constraints import add_document_and_chunk


def test_citation_requires_authentication(environment):
    owner, _, _, _ = environment

    response = owner.get(
        f"/documents/01_notes.md/citation/{uuid.uuid4()}",
        params={"document_id": str(uuid.uuid4())},
        headers={"X-Workspace-ID": str(uuid.uuid4())},
    )

    assert response.status_code == 401


def test_citation_is_limited_to_the_selected_workspace(environment):
    owner, other, connection, _ = environment

    _, owner_csrf = register(owner)
    _, other_csrf = register(other)

    owner_workspace = workspace(owner, owner_csrf, "Owner workspace")
    other_workspace = workspace(other, other_csrf, "Other workspace")

    document_id, chunk_id = add_document_and_chunk(
        connection, owner_workspace, "01_notes.md"
    )

    path = f"/documents/01_notes.md/citation/{chunk_id}"
    params = {"document_id": str(document_id)}

    response = owner.get(
        path,
        params=params,
        headers={"X-Workspace-ID": owner_workspace},
    )

    assert response.status_code == 200, response.text
    assert response.json()["citation"]["text"] == "Test passage."
    assert response.json()["content"] == "Test passage."

    # Another user cannot select the owner's workspace.
    response = other.get(
        path,
        params=params,
        headers={"X-Workspace-ID": owner_workspace},
    )

    assert response.status_code == 404

    # Nor can they retrieve the owner's source from their own workspace.
    response = other.get(
        path,
        params=params,
        headers={"X-Workspace-ID": other_workspace},
    )

    assert response.status_code == 404


def test_old_citation_does_not_open_replacement_document(environment):
    owner, _, connection, _ = environment

    _, csrf = register(owner)
    workspace_id = workspace(owner, csrf, "Test workspace")

    old_document_id, old_chunk_id = add_document_and_chunk(
        connection, workspace_id, "01_notes.md"
    )

    connection.execute(
        delete(Document).where(Document.id == old_document_id)
    )

    new_document_id, new_chunk_id = add_document_and_chunk(
        connection, workspace_id, "01_notes.md"
    )

    # Simulate a replacement with the same source chunk ID.
    connection.execute(
        update(DocumentChunk)
        .where(DocumentChunk.id == new_chunk_id)
        .values(source_chunk_id=str(old_chunk_id))
    )

    response = owner.get(
        f"/documents/01_notes.md/citation/{old_chunk_id}",
        params={"document_id": str(old_document_id)},
        headers={"X-Workspace-ID": workspace_id},
    )

    assert new_document_id != old_document_id
    assert response.status_code == 404