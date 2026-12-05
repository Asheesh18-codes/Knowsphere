import uuid
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

import app.main as main


WORKSPACE_ID = uuid.UUID("44444444-4444-4444-8444-444444444444")


class FakeEngine:
    @contextmanager
    def connect(self):
        yield object()


@pytest.fixture
def client_setup(monkeypatch):
    main.app.dependency_overrides[main.get_embedding_model] = (
        lambda: object()
    )
    main.app.dependency_overrides[main.get_chunks] = (
        lambda: [{"chunk_id": "json-chunk", "filename": "notes.md"}]
    )
    main.app.dependency_overrides[main.get_groq_client] = lambda: object()

    monkeypatch.setattr(
        main,
        "classify_question",
        lambda client, question: "CLEAR",
    )

    monkeypatch.setattr(
        main,
        "generate_answer",
        lambda client, question, results: {
            "answer": "Example answer.",
            "sources": results,
            "citation_warning": None,
        },
    )

    try:
        with TestClient(main.app) as client:
            yield client
    finally:
        main.app.dependency_overrides.clear()


def test_json_mode_uses_json_search(client_setup, monkeypatch):
    monkeypatch.setattr(main, "get_search_mode", lambda: "json")

    monkeypatch.setattr(
        main,
        "search_chunks",
        lambda query, model, chunks, top_k: chunks,
    )

    def unexpected_postgres(*args, **kwargs):
        raise AssertionError("PostgreSQL search should not run.")

    monkeypatch.setattr(
        main,
        "search_postgres_chunks",
        unexpected_postgres,
    )

    response = client_setup.post(
        "/ask",
        json={"question": "What is in the notes?"},
    )

    assert response.status_code == 200
    assert response.json()["sources"][0]["chunk_id"] == "json-chunk"


def test_postgres_mode_uses_configured_workspace(
    client_setup,
    monkeypatch,
):
    selected_id = uuid.uuid4()
    seen = {}

    monkeypatch.setattr(main, "get_search_mode", lambda: "postgres")
    monkeypatch.setattr(main, "get_dev_workspace_id", lambda: WORKSPACE_ID)
    monkeypatch.setattr(main, "get_database_engine", lambda: FakeEngine())

    def fake_selection(connection, workspace_id, filenames):
        assert workspace_id == WORKSPACE_ID
        assert filenames == ["notes.md"]
        return [selected_id]

    def fake_search(**kwargs):
        seen.update(kwargs)
        return [{"chunk_id": "postgres-chunk", "filename": "notes.md"}]

    monkeypatch.setattr(main, "select_postgres_document_ids", fake_selection)
    monkeypatch.setattr(main, "search_postgres_chunks", fake_search)

    response = client_setup.post(
        "/ask",
        json={
            "question": "What is in the notes?",
            "document_filenames": ["notes.md"],
        },
    )

    assert response.status_code == 200
    assert seen["workspace_id"] == WORKSPACE_ID
    assert seen["document_ids"] == [selected_id]
    assert response.json()["sources"][0]["chunk_id"] == "postgres-chunk"


def test_database_failure_returns_503(client_setup, monkeypatch):
    monkeypatch.setattr(main, "get_search_mode", lambda: "postgres")
    monkeypatch.setattr(main, "get_dev_workspace_id", lambda: WORKSPACE_ID)

    class BrokenEngine:
        def connect(self):
            raise OperationalError("connect", {}, Exception("unavailable"))

    monkeypatch.setattr(main, "get_database_engine", lambda: BrokenEngine())

    response = client_setup.post(
        "/ask",
        json={"question": "What is in the notes?"},
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "The search database is unavailable."


def test_delete_uses_postgres_mode(client_setup, monkeypatch):
    monkeypatch.setattr(main, "get_search_mode", lambda: "postgres")
    monkeypatch.setattr(main, "get_dev_workspace_id", lambda: WORKSPACE_ID)
    monkeypatch.setattr(main, "get_database_engine", lambda: FakeEngine())
    monkeypatch.setattr(main, "delete_postgres_document", lambda engine, workspace, filename: {"filename": filename, "chunks_removed": 1, "status": "deleted"})
    response = client_setup.delete("/documents/01_notes.md")
    assert response.status_code == 200
