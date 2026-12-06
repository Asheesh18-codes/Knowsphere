import pytest
from fastapi.testclient import TestClient

import app.main as main

@pytest.fixture(autouse=True)
def use_json_search(monkeypatch):
    monkeypatch.setattr(main, "get_search_mode", lambda: "json")

@pytest.fixture
def scoped_client(monkeypatch):
    chunks = [
        {"chunk_id": "a1", "filename": "01_alpha.md"},
        {"chunk_id": "a2", "filename": "01_alpha.md"},
        {"chunk_id": "b1", "filename": "02_beta.md"},
    ]

    main.app.dependency_overrides[main.get_embedding_model] = (
        lambda: object()
    )
    main.app.dependency_overrides[main.get_chunks] = lambda: chunks
    main.app.dependency_overrides[main.get_groq_client] = lambda: object()

    monkeypatch.setattr(
        main,
        "list_documents",
        lambda: [
            {"filename": "01_alpha.md"},
            {"filename": "02_beta.md"},
            {"filename": "03_unindexed.md"},
        ],
    )

    monkeypatch.setattr(
        main,
        "classify_question",
        lambda client, question: "CLEAR",
    )

    seen = {"filenames": None}

    def fake_search(query, model, chunks, top_k):
        seen["filenames"] = [chunk["filename"] for chunk in chunks]

        return [
            {
                "chunk_id": chunk["chunk_id"],
                "filename": chunk["filename"],
                "heading": "Section",
                "text": "Example passage.",
                "score": 0.9,
            }
            for chunk in chunks
        ]

    def fake_answer(client, question, results):
        return {
            "answer": "Example answer.",
            "sources": results,
            "citation_warning": None,
        }

    monkeypatch.setattr(main, "search_chunks", fake_search)
    monkeypatch.setattr(main, "generate_answer", fake_answer)

    try:
        with TestClient(main.app) as client:
            yield client, seen
    finally:
        main.app.dependency_overrides.clear()


def test_omitted_selection_searches_all_documents(scoped_client):
    client, seen = scoped_client

    response = client.post(
        "/ask",
        json={"question": "What is in the documents?"},
    )

    assert response.status_code == 200
    assert seen["filenames"] == [
        "01_alpha.md",
        "01_alpha.md",
        "02_beta.md",
    ]


def test_single_document_selection(scoped_client):
    client, seen = scoped_client

    response = client.post(
        "/ask",
        json={
            "question": "What is in this document?",
            "document_filenames": ["02_beta.md"],
        },
    )

    assert response.status_code == 200
    assert seen["filenames"] == ["02_beta.md"]
    assert {
        source["filename"]
        for source in response.json()["sources"]
    } == {"02_beta.md"}


def test_multiple_document_selection(scoped_client):
    client, seen = scoped_client

    response = client.post(
        "/ask",
        json={
            "question": "What is in these documents?",
            "document_filenames": [
                "01_alpha.md",
                "02_beta.md",
            ],
        },
    )

    assert response.status_code == 200
    assert set(seen["filenames"]) == {
        "01_alpha.md",
        "02_beta.md",
    }


def test_unknown_document_returns_404(scoped_client):
    client, seen = scoped_client

    response = client.post(
        "/ask",
        json={
            "question": "What is in this document?",
            "document_filenames": ["99_missing.md"],
        },
    )

    assert response.status_code == 404
    assert response.json()["detail"]["filenames"] == ["99_missing.md"]
    assert seen["filenames"] is None


def test_unindexed_document_returns_409(scoped_client):
    client, seen = scoped_client

    response = client.post(
        "/ask",
        json={
            "question": "What is in these documents?",
            "document_filenames": [
                "01_alpha.md",
                "03_unindexed.md",
            ],
        },
    )

    assert response.status_code == 409
    assert response.json()["detail"]["filenames"] == [
        "03_unindexed.md"
    ]
    assert seen["filenames"] is None


@pytest.mark.parametrize(
    "selection",
    [
        [],
        ["../secret.md"],
        ["notes.docx"],
        ["01_alpha.md", "01_alpha.md"],
    ],
)
def test_invalid_selection_returns_422(scoped_client, selection):
    client, seen = scoped_client

    response = client.post(
        "/ask",
        json={
            "question": "What is in this document?",
            "document_filenames": selection,
        },
    )

    assert response.status_code == 422
    assert seen["filenames"] is None