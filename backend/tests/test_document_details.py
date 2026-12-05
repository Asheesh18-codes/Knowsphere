import json

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app import document_service

@pytest.fixture(autouse=True)
def use_json_mode(monkeypatch):
    monkeypatch.setattr(main, "get_search_mode", lambda: "json")
    
@pytest.fixture
def document_files(tmp_path, monkeypatch):
    documents = tmp_path / "documents"
    documents.mkdir()

    index = tmp_path / "embedded_chunks.json"

    monkeypatch.setattr(document_service, "DOCUMENTS_DIR", documents)
    monkeypatch.setattr(document_service, "INDEX_PATH", index)

    return documents, index


def write_index(path, chunks):
    path.write_text(json.dumps(chunks), encoding="utf-8")


def test_returns_document_details_and_preview(document_files):
    documents, index = document_files

    (documents / "01_notes.md").write_text(
        "# My Notes\n\n## Introduction\nHello.\n",
        encoding="utf-8",
    )

    write_index(
        index,
        [
            {
                "filename": "01_notes.md",
                "chunk_id": "chunk-1",
                "heading": "Introduction",
            },
            {
                "filename": "02_other.md",
                "chunk_id": "chunk-2",
                "heading": "Other",
            },
        ],
    )

    result = document_service.get_document_details("01_notes.md")

    assert result["filename"] == "01_notes.md"
    assert result["title"] == "My Notes"
    assert "## Introduction" in result["content"]
    assert result["chunk_count"] == 1
    assert result["indexed_headings"] == ["Introduction"]


def test_document_without_indexed_chunks(document_files):
    documents, index = document_files

    (documents / "01_notes.md").write_text(
        "# Notes\n\n## Section\nText.",
        encoding="utf-8",
    )
    write_index(index, [])

    result = document_service.get_document_details("01_notes.md")

    assert result["chunk_count"] == 0
    assert result["indexed_headings"] == []


@pytest.mark.parametrize(
    "filename",
    [
        "../secret.md",
        r"..\secret.md",
        "notes.txt",
        "README.md",
    ],
)
def test_rejects_invalid_filenames(document_files, filename):
    with pytest.raises(ValueError, match="Invalid document filename"):
        document_service.get_document_details(filename)


def test_missing_document_returns_404(document_files):
    _, index = document_files
    write_index(index, [])

    client = TestClient(main.app)
    response = client.get("/documents/01_missing.md")

    assert response.status_code == 404


def test_invalid_filename_returns_400(document_files):
    client = TestClient(main.app)
    response = client.get("/documents/notes.txt")

    assert response.status_code == 400


def test_valid_document_endpoint(document_files):
    documents, index = document_files

    (documents / "01_notes.md").write_text(
        "# Notes\n\n## Section\nText.",
        encoding="utf-8",
    )
    write_index(
        index,
        [
            {
                "filename": "01_notes.md",
                "chunk_id": "chunk-1",
                "heading": "Section",
            }
        ],
    )

    client = TestClient(main.app)
    response = client.get("/documents/01_notes.md")

    assert response.status_code == 200
    assert response.json()["title"] == "Notes"
    assert response.json()["chunk_count"] == 1
    assert response.json()["indexed_headings"] == ["Section"]


def test_unreadable_index_returns_503(document_files):
    documents, _ = document_files

    (documents / "01_notes.md").write_text(
        "# Notes\n\n## Section\nText.",
        encoding="utf-8",
    )

    client = TestClient(main.app)
    response = client.get("/documents/01_notes.md")

    assert response.status_code == 503