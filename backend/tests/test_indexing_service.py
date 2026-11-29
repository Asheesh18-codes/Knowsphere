import json

import pytest

from app import indexing_service


def test_rejects_existing_filename_without_overwriting(tmp_path, monkeypatch):
    documents_dir = tmp_path / "documents"
    documents_dir.mkdir()

    existing = documents_dir / "09_notes.md"
    existing.write_text("# Original", encoding="utf-8")

    index_path = tmp_path / "embedded_chunks.json"
    index_path.write_text(json.dumps([{"embedding": [1.0]}]), encoding="utf-8")

    monkeypatch.setattr(indexing_service, "DOCUMENTS_DIR", documents_dir)
    monkeypatch.setattr(indexing_service, "INDEX_PATH", index_path)

    with pytest.raises(ValueError, match="already exists"):
        indexing_service.index_markdown_upload(
            "09_notes.md",
            b"# Replacement\n\n## Section\nText",
            model=None,
        )

    assert existing.read_text(encoding="utf-8") == "# Original"