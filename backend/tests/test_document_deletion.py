import json

import pytest

from app import indexing_service


@pytest.fixture
def document_store(tmp_path, monkeypatch):
    documents = tmp_path / "documents"
    documents.mkdir()

    backups = tmp_path / "deleted"
    index_path = tmp_path / "embedded_chunks.json"

    (documents / "09_test.md").write_text(
        "# Test\n\n## Topic\nTest content.",
        encoding="utf-8",
    )
    (documents / "01_other.md").write_text(
        "# Other\n\n## Topic\nOther content.",
        encoding="utf-8",
    )

    index_path.write_text(
        json.dumps(
            [
                {"chunk_id": "test-1", "filename": "09_test.md"},
                {"chunk_id": "test-2", "filename": "09_test.md"},
                {"chunk_id": "other-1", "filename": "01_other.md"},
            ]
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(indexing_service, "DOCUMENTS_DIR", documents)
    monkeypatch.setattr(indexing_service, "DELETED_DOCUMENTS_DIR", backups)
    monkeypatch.setattr(indexing_service, "INDEX_PATH", index_path)

    return documents, backups, index_path


def test_delete_removes_only_selected_chunks_and_backs_up_file(document_store):
    documents, backups, index_path = document_store

    result = indexing_service.delete_indexed_document("09_test.md")

    assert result["chunks_removed"] == 2
    assert not (documents / "09_test.md").exists()
    assert (documents / "01_other.md").exists()
    assert len(list(backups.glob("09_test_*.md"))) == 1

    remaining = json.loads(index_path.read_text(encoding="utf-8"))
    assert [chunk["chunk_id"] for chunk in remaining] == ["other-1"]


def test_delete_rejects_invalid_filename(document_store):
    with pytest.raises(ValueError, match="Invalid document filename"):
        indexing_service.delete_indexed_document("../09_test.md")


def test_delete_rejects_missing_document(document_store):
    with pytest.raises(FileNotFoundError):
        indexing_service.delete_indexed_document("10_missing.md")