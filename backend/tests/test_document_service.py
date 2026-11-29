from app import document_service


def test_lists_markdown_documents_and_excludes_readme(tmp_path, monkeypatch):
    (tmp_path / "notes.md").write_text("# Notes", encoding="utf-8")
    (tmp_path / "README.md").write_text("# Readme", encoding="utf-8")
    (tmp_path / "other.txt").write_text("Not Markdown", encoding="utf-8")

    monkeypatch.setattr(document_service, "DOCUMENTS_DIR", tmp_path)

    documents = document_service.list_documents()

    assert len(documents) == 1
    assert documents[0]["filename"] == "notes.md"
    assert documents[0]["size_bytes"] > 0