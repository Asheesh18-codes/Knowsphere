import pytest

from app.document_reader import read_markdown_document


def test_reads_title_and_content(tmp_path):
    document = tmp_path / "notes.md"
    document.write_text(
        "# Database Indexing Guide\n\nIndexes make some reads faster.\n",
        encoding="utf-8",
    )

    result = read_markdown_document(document)

    assert result["filename"] == "notes.md"
    assert result["title"] == "Database Indexing Guide"
    assert "Indexes make some reads faster." in result["content"]


def test_rejects_empty_document(tmp_path):
    document = tmp_path / "empty.md"
    document.write_text("  \n", encoding="utf-8")

    with pytest.raises(ValueError, match="document is empty"):
        read_markdown_document(document)


def test_rejects_document_without_title(tmp_path):
    document = tmp_path / "untitled.md"
    document.write_text("Some notes without a heading.", encoding="utf-8")

    with pytest.raises(ValueError, match="No level-one Markdown heading"):
        read_markdown_document(document)