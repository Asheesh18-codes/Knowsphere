import os
import uuid
from pathlib import Path

import pytest
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from app import postgres_search_service
from app.embedding_service import EMBEDDING_MODEL
from app.models import Document, DocumentChunk, User, Workspace


BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")


@pytest.fixture
def connection():
    url_text = os.environ.get("TEST_DATABASE_URL")

    if not url_text:
        pytest.fail("TEST_DATABASE_URL is not configured.")

    url = make_url(url_text)

    if url.database != "knowsphere_test":
        pytest.fail("TEST_DATABASE_URL must point to knowsphere_test.")

    engine = create_engine(url)

    try:
        with engine.connect() as conn:
            transaction = conn.begin()

            try:
                yield conn
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def add_workspace(connection):
    user_id = uuid.uuid4()
    workspace_id = uuid.uuid4()

    connection.execute(
        User.__table__.insert().values(
            id=user_id,
            email=f"{user_id}@example.test",
        )
    )

    connection.execute(
        Workspace.__table__.insert().values(
            id=workspace_id,
            owner_id=user_id,
            name="Search test",
        )
    )

    return workspace_id


def add_document(connection, workspace_id, filename, status="ready"):
    document_id = uuid.uuid4()

    connection.execute(
        Document.__table__.insert().values(
            id=document_id,
            workspace_id=workspace_id,
            filename=filename,
            title=filename,
            file_type="markdown",
            storage_location=f"test/{filename}",
            status=status,
        )
    )

    return document_id


def add_chunk(
    connection,
    document_id,
    chunk_id,
    vector,
    model=EMBEDDING_MODEL,
):
    connection.execute(
        DocumentChunk.__table__.insert().values(
            id=uuid.uuid4(),
            document_id=document_id,
            source_chunk_id=chunk_id,
            chunk_order=1,
            heading="Section",
            page_number=None,
            content=f"Text for {chunk_id}",
            embedding_text=f"Text for {chunk_id}",
            embedding=vector,
            embedding_model=model,
            chunking_version="section-v1",
        )
    )


@pytest.fixture
def query_embedding(monkeypatch):
    vector = [1.0] + [0.0] * 383

    monkeypatch.setattr(
        postgres_search_service,
        "embed_texts",
        lambda model, texts: [vector],
    )

    return vector


def test_ranks_results_and_returns_existing_format(
    connection,
    query_embedding,
):
    workspace_id = add_workspace(connection)

    first_document = add_document(connection, workspace_id, "first.md")
    second_document = add_document(connection, workspace_id, "second.md")

    add_chunk(
        connection,
        first_document,
        "less-relevant",
        [0.0, 1.0] + [0.0] * 382,
    )
    add_chunk(
        connection,
        second_document,
        "more-relevant",
        query_embedding,
    )

    results = postgres_search_service.search_postgres_chunks(
        connection,
        workspace_id,
        "test question",
        model=object(),
        top_k=2,
    )

    assert [result["chunk_id"] for result in results] == [
        "more-relevant",
        "less-relevant",
    ]
    assert results[0]["score"] == pytest.approx(1.0)
    assert results[0]["filename"] == "second.md"
    assert results[0]["document_title"] == "second.md"
    assert results[0]["heading"] == "Section"
    assert results[0]["section_order"] == 1
    assert results[0]["text"] == "Text for more-relevant"


def test_filters_workspace_and_selected_documents(
    connection,
    query_embedding,
):
    first_workspace = add_workspace(connection)
    second_workspace = add_workspace(connection)

    selected = add_document(connection, first_workspace, "selected.md")
    other = add_document(connection, first_workspace, "other.md")
    outside = add_document(connection, second_workspace, "outside.md")

    add_chunk(connection, selected, "selected", query_embedding)
    add_chunk(connection, other, "other", query_embedding)
    add_chunk(connection, outside, "outside", query_embedding)

    results = postgres_search_service.search_postgres_chunks(
        connection,
        first_workspace,
        "test question",
        model=object(),
        document_ids=[selected, outside],
    )

    assert [result["chunk_id"] for result in results] == ["selected"]


def test_ignores_unready_documents_and_other_models(
    connection,
    query_embedding,
):
    workspace_id = add_workspace(connection)

    ready = add_document(connection, workspace_id, "ready.md")
    pending = add_document(
        connection,
        workspace_id,
        "pending.md",
        status="pending",
    )
    incompatible = add_document(
        connection,
        workspace_id,
        "other-model.md",
    )

    add_chunk(connection, ready, "ready", query_embedding)
    add_chunk(connection, pending, "pending", query_embedding)
    add_chunk(
        connection,
        incompatible,
        "other-model",
        query_embedding,
        model="different-model",
    )

    results = postgres_search_service.search_postgres_chunks(
        connection,
        workspace_id,
        "test question",
        model=object(),
    )

    assert [result["chunk_id"] for result in results] == ["ready"]


def test_no_matching_documents_returns_empty(
    connection,
    query_embedding,
):
    workspace_id = add_workspace(connection)

    results = postgres_search_service.search_postgres_chunks(
        connection,
        workspace_id,
        "test question",
        model=object(),
        document_ids=[uuid.uuid4()],
    )

    assert results == []


@pytest.mark.parametrize(
    "query, top_k, document_ids",
    [
        (" ", 5, None),
        ("question", 0, None),
        ("question", 5, []),
    ],
)
def test_rejects_invalid_inputs(
    connection,
    query_embedding,
    query,
    top_k,
    document_ids,
):
    with pytest.raises(ValueError):
        postgres_search_service.search_postgres_chunks(
            connection,
            uuid.uuid4(),
            query,
            model=object(),
            top_k=top_k,
            document_ids=document_ids,
        )


def test_rejects_wrong_query_dimensions(connection, monkeypatch):
    monkeypatch.setattr(
        postgres_search_service,
        "embed_texts",
        lambda model, texts: [[1.0, 0.0]],
    )

    with pytest.raises(ValueError, match="dimension mismatch"):
        postgres_search_service.search_postgres_chunks(
            connection,
            uuid.uuid4(),
            "test question",
            model=object(),
        )