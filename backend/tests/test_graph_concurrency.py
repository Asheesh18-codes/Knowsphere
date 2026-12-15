import pytest
import app.graph_service as graph_service
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Event

from dotenv import dotenv_values
from sqlalchemy import create_engine, delete, func, select, text
from sqlalchemy.engine import make_url

import app.postgres_document_service as documents
from app.graph_service import save_relation
from app.models import (
    Document,
    DocumentChunk,
    GraphEntity,
    GraphRelation,
    User,
    Workspace,
)


def test_graph_write_and_document_delete_are_serialized(monkeypatch):
    settings = dotenv_values(".env")
    url = make_url(settings["TEST_DATABASE_URL"])

    assert url.database == "knowsphere_test"
    assert url.host in ("localhost", "127.0.0.1")

    engine = create_engine(
        url,
        connect_args={
            "connect_timeout": 5,
            "options": "-c lock_timeout=10000 -c statement_timeout=15000",
        },
    )

    user_id = uuid.uuid4()
    workspace_id = uuid.uuid4()
    document_id = uuid.uuid4()
    chunk_id = uuid.uuid4()
    filename = "01_race_test.md"

    graph_written = Event()
    allow_graph_commit = Event()
    deletion_attempting_lock = Event()
    deletion_pid = {}

    original_lock = documents.lock_graph_workspace

    def observe_deletion_lock(connection, selected_workspace):
        deletion_pid["value"] = connection.execute(
            select(func.pg_backend_pid())
        ).scalar_one()

        deletion_attempting_lock.set()
        original_lock(connection, selected_workspace)

    monkeypatch.setattr(
        documents,
        "lock_graph_workspace",
        observe_deletion_lock,
    )

    def write_graph():
        with engine.begin() as connection:
            save_relation(
                connection,
                workspace_id=workspace_id,
                document_id=document_id,
                chunk_id=chunk_id,
                source_name="PostgreSQL",
                source_type="technology",
                relation_type="USES",
                target_name="Indexes",
                target_type="concept",
                extraction_version="concurrency-test",
            )

            graph_written.set()

            if not allow_graph_commit.wait(timeout=15):
                raise TimeoutError("Graph transaction was not released.")

    def delete_document():
        return documents.delete_postgres_document(
            engine,
            workspace_id,
            filename,
        )

    try:
        # Set up committed records visible to both worker connections.
        with engine.begin() as connection:
            connection.execute(
                User.__table__.insert().values(
                    id=user_id,
                    email=f"graph-race-{user_id.hex}@example.com",
                )
            )

            connection.execute(
                Workspace.__table__.insert().values(
                    id=workspace_id,
                    owner_id=user_id,
                    name="Graph concurrency test",
                )
            )

            connection.execute(
                Document.__table__.insert().values(
                    id=document_id,
                    workspace_id=workspace_id,
                    filename=filename,
                    title="Race test",
                    file_type="markdown",
                    storage_location="database",
                    source_content="PostgreSQL uses indexes.",
                    status="ready",
                )
            )

            connection.execute(
                DocumentChunk.__table__.insert().values(
                    id=chunk_id,
                    document_id=document_id,
                    source_chunk_id=str(chunk_id),
                    chunk_order=1,
                    heading="Indexes",
                    content="PostgreSQL uses indexes.",
                    embedding_text="PostgreSQL uses indexes.",
                    embedding=[1.0] + [0.0] * 383,
                    embedding_model=(
                        "sentence-transformers/all-MiniLM-L6-v2"
                    ),
                    chunking_version="test",
                )
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            try:
                writer = executor.submit(write_graph)
                assert graph_written.wait(timeout=20)

                deleter = executor.submit(delete_document)
                assert deletion_attempting_lock.wait(timeout=10)

                # Use a third connection only to observe the lock.
                deadline = time.monotonic() + 5
                waiting = False

                with engine.connect() as observer:
                    while time.monotonic() < deadline:
                        waiting = observer.execute(
                            text(
                                """
                                SELECT EXISTS (
                                    SELECT 1
                                    FROM pg_locks
                                    WHERE pid = :pid
                                      AND locktype = 'advisory'
                                      AND NOT granted
                                )
                                """
                            ),
                            {"pid": deletion_pid["value"]},
                        ).scalar_one()

                        if waiting:
                            break

                        time.sleep(0.05)

                assert waiting, "Deletion did not wait for the graph lock."

            finally:
                # Release the writer even if an assertion fails.
                allow_graph_commit.set()

            writer.result(timeout=15)
            result = deleter.result(timeout=15)
            assert result["status"] == "deleted"

        with engine.connect() as connection:
            assert connection.execute(
                select(Document.id).where(Document.id == document_id)
            ).first() is None

            assert connection.execute(
                select(GraphRelation.id).where(
                    GraphRelation.workspace_id == workspace_id
                )
            ).first() is None

            assert connection.execute(
                select(GraphEntity.id).where(
                    GraphEntity.workspace_id == workspace_id
                )
            ).first() is None

    finally:
        # Remove only this test's temporary records.
        with engine.begin() as connection:
            connection.execute(
                delete(Workspace).where(Workspace.id == workspace_id)
            )
            connection.execute(
                delete(User).where(User.id == user_id)
            )

        engine.dispose()

def test_document_delete_before_graph_write(monkeypatch):
    settings = dotenv_values(".env")
    url = make_url(settings["TEST_DATABASE_URL"])

    assert url.database == "knowsphere_test"
    assert url.host in ("localhost", "127.0.0.1")

    engine = create_engine(
        url,
        connect_args={
            "connect_timeout": 5,
            "options": "-c lock_timeout=10000 -c statement_timeout=15000",
        },
    )

    user_id = uuid.uuid4()
    workspace_id = uuid.uuid4()
    document_id = uuid.uuid4()
    chunk_id = uuid.uuid4()
    filename = "02_reverse_race.md"

    deletion_ready = Event()
    allow_delete_commit = Event()
    writer_attempting_lock = Event()
    writer_pid = {}

    original_cleanup = documents.cleanup_orphan_graph
    original_graph_lock = graph_service.lock_graph_workspace

    def hold_deletion(connection, selected_workspace):
        # Perform cleanup, but keep the deletion transaction open.
        original_cleanup(connection, selected_workspace)
        deletion_ready.set()

        if not allow_delete_commit.wait(timeout=15):
            raise TimeoutError("Deletion transaction was not released.")

    def observe_writer_lock(connection, selected_workspace):
        writer_pid["value"] = connection.execute(
            select(func.pg_backend_pid())
        ).scalar_one()

        writer_attempting_lock.set()
        original_graph_lock(connection, selected_workspace)

    def delete_document():
        return documents.delete_postgres_document(
            engine,
            workspace_id,
            filename,
        )

    def write_graph():
        with engine.begin() as connection:
            save_relation(
                connection,
                workspace_id=workspace_id,
                document_id=document_id,
                chunk_id=chunk_id,
                source_name="PostgreSQL",
                source_type="technology",
                relation_type="USES",
                target_name="Indexes",
                target_type="concept",
                extraction_version="concurrency-test",
            )

    try:
        with engine.begin() as connection:
            connection.execute(
                User.__table__.insert().values(
                    id=user_id,
                    email=f"graph-reverse-{user_id.hex}@example.com",
                )
            )

            connection.execute(
                Workspace.__table__.insert().values(
                    id=workspace_id,
                    owner_id=user_id,
                    name="Reverse graph concurrency test",
                )
            )

            connection.execute(
                Document.__table__.insert().values(
                    id=document_id,
                    workspace_id=workspace_id,
                    filename=filename,
                    title="Reverse race test",
                    file_type="markdown",
                    storage_location="database",
                    source_content="PostgreSQL uses indexes.",
                    status="ready",
                )
            )

            connection.execute(
                DocumentChunk.__table__.insert().values(
                    id=chunk_id,
                    document_id=document_id,
                    source_chunk_id=str(chunk_id),
                    chunk_order=1,
                    heading="Indexes",
                    content="PostgreSQL uses indexes.",
                    embedding_text="PostgreSQL uses indexes.",
                    embedding=[1.0] + [0.0] * 383,
                    embedding_model=(
                        "sentence-transformers/all-MiniLM-L6-v2"
                    ),
                    chunking_version="test",
                )
            )

            # Give deletion an existing graph relationship to clean up.
            save_relation(
                connection,
                workspace_id=workspace_id,
                document_id=document_id,
                chunk_id=chunk_id,
                source_name="PostgreSQL",
                source_type="technology",
                relation_type="USES",
                target_name="Indexes",
                target_type="concept",
                extraction_version="concurrency-test",
            )

        # Install these after setup so they only affect the race.
        monkeypatch.setattr(
            documents, "cleanup_orphan_graph", hold_deletion
        )
        monkeypatch.setattr(
            graph_service, "lock_graph_workspace", observe_writer_lock
        )

        with ThreadPoolExecutor(max_workers=2) as executor:
            try:
                deleter = executor.submit(delete_document)
                assert deletion_ready.wait(timeout=20)

                writer = executor.submit(write_graph)
                assert writer_attempting_lock.wait(timeout=10)

                deadline = time.monotonic() + 5
                waiting = False

                with engine.connect() as observer:
                    while time.monotonic() < deadline:
                        waiting = observer.execute(
                            text(
                                """
                                SELECT EXISTS (
                                    SELECT 1
                                    FROM pg_locks
                                    WHERE pid = :pid
                                      AND locktype = 'advisory'
                                      AND NOT granted
                                )
                                """
                            ),
                            {"pid": writer_pid["value"]},
                        ).scalar_one()

                        if waiting:
                            break

                        time.sleep(0.05)

                assert waiting, "Graph write did not wait for deletion."

            finally:
                allow_delete_commit.set()

            result = deleter.result(timeout=15)
            assert result["status"] == "deleted"

            with pytest.raises(
                ValueError,
                match="Source chunk is unavailable",
            ):
                writer.result(timeout=15)

        with engine.connect() as connection:
            assert connection.execute(
                select(Document.id).where(Document.id == document_id)
            ).first() is None

            assert connection.execute(
                select(GraphRelation.id).where(
                    GraphRelation.workspace_id == workspace_id
                )
            ).first() is None

            assert connection.execute(
                select(GraphEntity.id).where(
                    GraphEntity.workspace_id == workspace_id
                )
            ).first() is None

    finally:
        with engine.begin() as connection:
            connection.execute(
                delete(Workspace).where(Workspace.id == workspace_id)
            )
            connection.execute(
                delete(User).where(User.id == user_id)
            )

        engine.dispose()