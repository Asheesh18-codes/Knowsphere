import os
import uuid
from pathlib import Path

import pytest
from dotenv import load_dotenv
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError, StatementError

from app.models import Document, DocumentChunk, User, Workspace


BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")


@pytest.fixture
def connection():
    url_text = os.environ.get("TEST_DATABASE_URL")

    if not url_text:
        pytest.fail("TEST_DATABASE_URL is not configured.")

    url = make_url(url_text)

    # Prevent these tests from accidentally targeting the development DB.
    if url.database != "knowsphere_test":
        pytest.fail(
            "TEST_DATABASE_URL must point to knowsphere_test."
        )

    engine = create_engine(url)

    with engine.connect() as conn:
        transaction = conn.begin()

        try:
            yield conn
        finally:
            transaction.rollback()

    engine.dispose()


def make_user(connection):
    user_id = uuid.uuid4()

    connection.execute(
        User.__table__.insert().values(
            id=user_id,
            email=f"{user_id}@example.test",
        )
    )

    return user_id


def make_workspace(connection, owner_id):
    workspace_id = uuid.uuid4()

    connection.execute(
        Workspace.__table__.insert().values(
            id=workspace_id,
            owner_id=owner_id,
            name="Test workspace",
        )
    )

    return workspace_id


def make_document(connection, workspace_id, filename="notes.md"):
    document_id = uuid.uuid4()

    connection.execute(
        Document.__table__.insert().values(
            id=document_id,
            workspace_id=workspace_id,
            filename=filename,
            title="Notes",
            file_type="markdown",
            storage_location="test/notes.md",
            status="ready",
        )
    )

    return document_id


def chunk_values(document_id, embedding=None):
    return {
        "id": uuid.uuid4(),
        "document_id": document_id,
        "source_chunk_id": "test-chunk",
        "chunk_order": 1,
        "heading": "Section",
        "page_number": None,
        "content": "Example passage.",
        "embedding_text": "Document: Notes\nSection: Section\nExample passage.",
        "embedding": embedding if embedding is not None else [0.1] * 384,
        "embedding_model": "sentence-transformers/all-MiniLM-L6-v2",
        "chunking_version": "section-v1",
    }


def test_workspace_requires_existing_owner(connection):
    with pytest.raises(IntegrityError):
        with connection.begin_nested():
            connection.execute(
                Workspace.__table__.insert().values(
                    id=uuid.uuid4(),
                    owner_id=uuid.uuid4(),
                    name="Invalid workspace",
                )
            )


def test_document_requires_existing_workspace(connection):
    with pytest.raises(IntegrityError):
        with connection.begin_nested():
            connection.execute(
                Document.__table__.insert().values(
                    id=uuid.uuid4(),
                    workspace_id=uuid.uuid4(),
                    filename="notes.md",
                    title="Notes",
                    file_type="markdown",
                    storage_location="test/notes.md",
                    status="ready",
                )
            )


def test_chunk_requires_existing_document(connection):
    with pytest.raises(IntegrityError):
        with connection.begin_nested():
            connection.execute(
                DocumentChunk.__table__.insert().values(
                    **chunk_values(uuid.uuid4())
                )
            )


def test_filename_is_unique_within_workspace(connection):
    owner_id = make_user(connection)
    workspace_id = make_workspace(connection, owner_id)

    make_document(connection, workspace_id, "notes.md")

    with pytest.raises(IntegrityError):
        with connection.begin_nested():
            make_document(connection, workspace_id, "notes.md")


def test_same_filename_allowed_in_different_workspaces(connection):
    owner_id = make_user(connection)
    first_workspace = make_workspace(connection, owner_id)
    second_workspace = make_workspace(connection, owner_id)

    first = make_document(connection, first_workspace, "notes.md")
    second = make_document(connection, second_workspace, "notes.md")

    assert first != second


def test_deleting_document_deletes_its_chunks(connection):
    owner_id = make_user(connection)
    workspace_id = make_workspace(connection, owner_id)
    document_id = make_document(connection, workspace_id)

    connection.execute(
        DocumentChunk.__table__.insert().values(
            **chunk_values(document_id)
        )
    )

    connection.execute(
        Document.__table__.delete().where(
            Document.__table__.c.id == document_id
        )
    )

    remaining = connection.execute(
        select(DocumentChunk.__table__.c.id).where(
            DocumentChunk.__table__.c.document_id == document_id
        )
    ).all()

    assert remaining == []


def test_invalid_document_status_is_rejected(connection):
    owner_id = make_user(connection)
    workspace_id = make_workspace(connection, owner_id)

    with pytest.raises(IntegrityError):
        with connection.begin_nested():
            connection.execute(
                Document.__table__.insert().values(
                    id=uuid.uuid4(),
                    workspace_id=workspace_id,
                    filename="invalid-status.md",
                    title="Notes",
                    file_type="markdown",
                    storage_location="test/notes.md",
                    status="unknown",
                )
            )


def test_nonpositive_page_number_is_rejected(connection):
    owner_id = make_user(connection)
    workspace_id = make_workspace(connection, owner_id)
    document_id = make_document(connection, workspace_id)

    values = chunk_values(document_id)
    values["page_number"] = 0

    with pytest.raises(IntegrityError):
        with connection.begin_nested():
            connection.execute(
                DocumentChunk.__table__.insert().values(**values)
            )


def test_wrong_embedding_dimensions_are_rejected(connection):
    owner_id = make_user(connection)
    workspace_id = make_workspace(connection, owner_id)
    document_id = make_document(connection, workspace_id)

    values = chunk_values(document_id, embedding=[0.1] * 383)

    with pytest.raises((StatementError, ValueError)):
        with connection.begin_nested():
            connection.execute(
                DocumentChunk.__table__.insert().values(**values)
            )