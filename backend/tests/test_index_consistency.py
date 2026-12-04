import json

import pytest

from app.index_consistency import check_index_consistency


def write_index(path, chunks):
    path.write_text(
        json.dumps(chunks),
        encoding="utf-8",
    )


def test_healthy_index(tmp_path):
    documents = tmp_path / "documents"
    documents.mkdir()

    (documents / "01_notes.md").write_text("# Notes", encoding="utf-8")
    (documents / "README.md").write_text("# Readme", encoding="utf-8")

    index = tmp_path / "index.json"
    write_index(
        index,
        [
            {"filename": "01_notes.md", "chunk_id": "chunk-1"},
            {"filename": "01_notes.md", "chunk_id": "chunk-2"},
        ],
    )

    report = check_index_consistency(documents, index)

    assert report["healthy"] is True
    assert report["document_count"] == 1
    assert report["chunk_count"] == 2
    assert report["documents_without_chunks"] == []
    assert report["missing_documents"] == []
    assert report["duplicate_chunk_ids"] == []
    assert report["invalid_chunks"] == []


def test_reports_document_without_chunks(tmp_path):
    documents = tmp_path / "documents"
    documents.mkdir()

    (documents / "01_indexed.md").write_text("# Indexed", encoding="utf-8")
    (documents / "02_missing.md").write_text("# Missing", encoding="utf-8")

    index = tmp_path / "index.json"
    write_index(
        index,
        [{"filename": "01_indexed.md", "chunk_id": "chunk-1"}],
    )

    report = check_index_consistency(documents, index)

    assert report["healthy"] is False
    assert report["documents_without_chunks"] == ["02_missing.md"]


def test_reports_chunks_for_missing_document(tmp_path):
    documents = tmp_path / "documents"
    documents.mkdir()

    index = tmp_path / "index.json"
    write_index(
        index,
        [{"filename": "01_deleted.md", "chunk_id": "chunk-1"}],
    )

    report = check_index_consistency(documents, index)

    assert report["healthy"] is False
    assert report["missing_documents"] == ["01_deleted.md"]


def test_reports_duplicate_chunk_ids(tmp_path):
    documents = tmp_path / "documents"
    documents.mkdir()

    (documents / "01_notes.md").write_text("# Notes", encoding="utf-8")

    index = tmp_path / "index.json"
    write_index(
        index,
        [
            {"filename": "01_notes.md", "chunk_id": "duplicate"},
            {"filename": "01_notes.md", "chunk_id": "duplicate"},
        ],
    )

    report = check_index_consistency(documents, index)

    assert report["healthy"] is False
    assert report["duplicate_chunk_ids"] == ["duplicate"]


def test_reports_invalid_chunk_metadata(tmp_path):
    documents = tmp_path / "documents"
    documents.mkdir()

    index = tmp_path / "index.json"
    write_index(
        index,
        [
            {"filename": "", "chunk_id": None},
            "not an object",
        ],
    )

    report = check_index_consistency(documents, index)

    assert report["healthy"] is False
    assert len(report["invalid_chunks"]) == 3


def test_rejects_missing_index(tmp_path):
    documents = tmp_path / "documents"
    documents.mkdir()

    with pytest.raises(FileNotFoundError, match="Embedding index not found"):
        check_index_consistency(documents, tmp_path / "missing.json")


@pytest.mark.parametrize(
    "contents, expected_message",
    [
        ("not JSON", "not valid UTF-8 JSON"),
        ('{"chunks": []}', "must contain a JSON list"),
        ("[]", "index is empty"),
    ],
)
def test_rejects_invalid_index(tmp_path, contents, expected_message):
    documents = tmp_path / "documents"
    documents.mkdir()

    index = tmp_path / "index.json"
    index.write_text(contents, encoding="utf-8")

    with pytest.raises(ValueError, match=expected_message):
        check_index_consistency(documents, index)