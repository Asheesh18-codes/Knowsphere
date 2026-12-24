import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from dotenv import dotenv_values
from sqlalchemy import create_engine, delete, func, select, update
from sqlalchemy.engine import make_url

import app.graph_build_service as graph_build
from app.models import (
    Document,
    DocumentChunk,
    GraphRelation,
    User,
    Workspace,
)
from tests.test_graph_constraints import add_document_and_chunk


def test_changed_source_is_not_saved_after_extraction(monkeypatch):
    settings = dotenv_values(".env")
    url = make_url(settings["TEST_DATABASE_URL"])

    # This test commits setup data so two connections can see it.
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

    extraction_started = Event()
    allow_extraction_to_finish = Event()

    def fake_extractor(client, text):
        assert text == "Test passage."
        extraction_started.set()

        if not allow_extraction_to_finish.wait(timeout=15):
            raise TimeoutError("Test did not release the extractor.")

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

    monkeypatch.setattr(
        graph_build, "extract_relationships", fake_extractor
    )

    try:
        # Commit the fixture so both worker connections can see it.
        with engine.begin() as connection:
            connection.execute(
                User.__table__.insert().values(
                    id=user_id,
                    email=f"graph-build-race-{user_id.hex}@example.com",
                )
            )

            connection.execute(
                Workspace.__table__.insert().values(
                    id=workspace_id,
                    owner_id=user_id,
                    name="Graph build concurrency test",
                )
            )

            document_id, chunk_id = add_document_and_chunk(
                connection, workspace_id, "01_race.md"
            )

        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(
                graph_build.build_graph_for_chunk,
                engine,
                workspace_id,
                document_id,
                chunk_id,
                object(),
            )

            try:
                assert extraction_started.wait(timeout=10)

                # A separate connection commits a source change while the
                # extractor is paused.
                with engine.begin() as connection:
                    connection.execute(
                        update(DocumentChunk)
                        .where(DocumentChunk.id == chunk_id)
                        .values(content="Changed passage.")
                    )
            finally:
                allow_extraction_to_finish.set()

            with pytest.raises(ValueError, match="changed during extraction"):
                future.result(timeout=20)

        with engine.connect() as connection:
            count = connection.execute(
                select(func.count())
                .select_from(GraphRelation)
                .where(GraphRelation.workspace_id == workspace_id)
            ).scalar_one()

        assert count == 0

    finally:
        allow_extraction_to_finish.set()

        # Remove only this test's temporary workspace and user.
        with engine.begin() as connection:
            connection.execute(
                delete(Workspace).where(Workspace.id == workspace_id)
            )
            connection.execute(
                delete(User).where(User.id == user_id)
            )

        engine.dispose()