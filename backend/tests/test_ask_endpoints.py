import pytest
import app.main as main
from fastapi.testclient import TestClient

from app.main import (
    app,
    get_chunks,
    get_embedding_model,
    get_groq_client,
)

@pytest.fixture(autouse=True)
def use_json_search(monkeypatch):
    monkeypatch.setattr(main, "get_search_mode", lambda: "json")

    
def test_ask_returns_answer_and_sources(monkeypatch):
    app.dependency_overrides[get_embedding_model] = lambda: object()
    app.dependency_overrides[get_chunks] = lambda: [{"chunk_id": "chunk-1"}]
    app.dependency_overrides[get_groq_client] = lambda: object()

    fake_results = [
        {
            "chunk_id": "chunk-1",
            "filename": "indexing.md",
            "heading": "Purpose",
            "text": "Indexes can speed up selected reads.",
            "score": 0.9,
        }
    ]

    def fake_search_chunks(query, model, chunks, top_k):
        assert query == "Why use an index?"
        assert top_k == 5
        return fake_results

    def fake_generate_answer(client, question, results):
        assert results == fake_results
        return {
            "answer": "Indexes can speed up reads. [S1]",
            "sources": [
                {
                    "label": "S1",
                    "filename": "indexing.md",
                    "heading": "Purpose",
                }
            ],
            "citation_warning": None,
        }

    monkeypatch.setattr("app.main.search_chunks", fake_search_chunks)
    monkeypatch.setattr("app.main.generate_answer", fake_generate_answer)
    monkeypatch.setattr(
        "app.main.classify_question",
        lambda client, question: "CLEAR",
    )

    try:
        with TestClient(app) as client:
            response = client.post(
                "/ask",
                json={"question": "Why use an index?", "top_k": 5},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "Indexes can speed up reads. [S1]"
    assert body["sources"][0]["label"] == "S1"
    assert body["citation_warning"] is None


def test_ask_rejects_blank_question():
    # Override dependencies so this validation test loads no model or API key.
    app.dependency_overrides[get_embedding_model] = lambda: object()
    app.dependency_overrides[get_chunks] = lambda: []
    app.dependency_overrides[get_groq_client] = lambda: object()

    try:
        with TestClient(app) as client:
            response = client.post(
                "/ask",
                json={"question": "   ", "top_k": 5},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422


def test_ask_rejects_invalid_top_k():
    app.dependency_overrides[get_embedding_model] = lambda: object()
    app.dependency_overrides[get_chunks] = lambda: []
    app.dependency_overrides[get_groq_client] = lambda: object()

    try:
        with TestClient(app) as client:
            response = client.post(
                "/ask",
                json={"question": "What is caching?", "top_k": 0},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422

def test_ask_returns_clarification_without_search(monkeypatch):
    app.dependency_overrides[get_embedding_model] = lambda: object()
    app.dependency_overrides[get_chunks] = lambda: [{"chunk_id": "chunk-1"}]
    app.dependency_overrides[get_groq_client] = lambda: object()

    monkeypatch.setattr(
        "app.main.classify_question",
        lambda client, question: "AMBIGUOUS",
    )

    def fail_if_called(*args, **kwargs):
        raise AssertionError("Search and answer generation must not run.")

    monkeypatch.setattr("app.main.search_chunks", fail_if_called)
    monkeypatch.setattr("app.main.generate_answer", fail_if_called)

    try:
        with TestClient(app) as client:
            response = client.post(
                "/ask",
                json={
                    "question": "What should I do about the index?",
                    "top_k": 5,
                },
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert "more context" in body["answer"]
    assert body["sources"] == []
    assert body["citation_warning"] is None

def test_ask_reports_classifier_failure_without_search(monkeypatch):
    app.dependency_overrides[get_embedding_model] = lambda: object()
    app.dependency_overrides[get_chunks] = lambda: [{"chunk_id": "chunk-1"}]
    app.dependency_overrides[get_groq_client] = lambda: object()

    def invalid_classification(client, question):
        raise ValueError("Unexpected classifier output")

    def fail_if_called(*args, **kwargs):
        raise AssertionError("Search must not run after classifier failure.")

    monkeypatch.setattr(
        "app.main.classify_question",
        invalid_classification,
    )
    monkeypatch.setattr("app.main.search_chunks", fail_if_called)

    try:
        with TestClient(app) as client:
            response = client.post(
                "/ask",
                json={"question": "What should I do?", "top_k": 5},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "The answer service returned an invalid response."
    )