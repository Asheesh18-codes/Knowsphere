import uuid

from sqlalchemy import update

from app.models import DocumentChunk
from tests.test_auth_workspace_isolation import environment, register, workspace
from tests.test_graph_constraints import add_document_and_chunk
from tests.test_graph_service import relationship


def test_graph_sources_include_reader_compatible_chunk_id(environment):
    owner, _, connection, _ = environment
    _, csrf = register(owner)

    workspace_id = uuid.UUID(workspace(owner, csrf, "Graph reader"))
    document_id, chunk_id = add_document_and_chunk(
        connection, workspace_id, "01_graph.md"
    )

    # Use a distinct value so the test catches accidental use of the UUID.
    reader_chunk_id = "reader-source-chunk-1"

    connection.execute(
        update(DocumentChunk)
        .where(DocumentChunk.id == chunk_id)
        .values(source_chunk_id=reader_chunk_id)
    )

    relationship(
        connection,
        workspace_id,
        document_id,
        chunk_id,
    )

    response = owner.get(
        "/graph",
        headers={"X-Workspace-ID": str(workspace_id)},
    )

    assert response.status_code == 200, response.text

    graph = response.json()
    assert graph["nodes"]
    assert graph["edges"]

    # Both node and edge sources should be usable by the reader.
    sources = [
        source
        for item in [*graph["nodes"], *graph["edges"]]
        for source in item["sources"]
    ]

    assert sources

    for source in sources:
        assert source["document_id"] == str(document_id)
        assert source["chunk_id"] == str(chunk_id)
        assert source["source_chunk_id"] == reader_chunk_id