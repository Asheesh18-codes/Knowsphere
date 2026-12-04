import json

import pytest

from app import rebuild_service


def make_document(directory, name, text):
    (directory / name).write_text(text, encoding="utf-8")


def valid_document(title="Notes"):
    return f"# {title}\n\n## First section\nUseful content.\n"


def test_rebuild_creates_complete_index(tmp_path, monkeypatch):
    documents = tmp_path / "documents"
    documents.mkdir()

    make_document(documents, "01_notes.md", valid_document())
    make_document(documents, "02_more.md", valid_document("More"))

    index = tmp_path / "data" / "embedded_chunks.json"
    index.parent.mkdir()
    index.write_text("old index", encoding="utf-8")

    monkeypatch.setattr(
        rebuild_service,
        "embed_texts",
        lambda model, texts: [[0.1, 0.2] for _ in texts],
    )

    result = rebuild_service.rebuild_index(
        object(),
        documents,
        index,
    )

    chunks = json.loads(index.read_text(encoding="utf-8"))

    assert result["document_count"] == 2
    assert result["chunk_count"] == 2
    assert result["embedding_dimensions"] == 2
    assert {chunk["filename"] for chunk in chunks} == {
        "01_notes.md",
        "02_more.md",
    }
    assert all(chunk["embedding"] == [0.1, 0.2] for chunk in chunks)
    assert not list(index.parent.glob("rebuild_*.tmp"))


def test_embedding_failure_preserves_existing_index(tmp_path, monkeypatch):
    documents = tmp_path / "documents"
    documents.mkdir()
    make_document(documents, "01_notes.md", valid_document())

    index = tmp_path / "embedded_chunks.json"
    original = b"existing index bytes"
    index.write_bytes(original)

    def fail_embedding(model, texts):
        raise RuntimeError("Embedding failed")

    monkeypatch.setattr(
        rebuild_service,
        "embed_texts",
        fail_embedding,
    )

    with pytest.raises(RuntimeError, match="Embedding failed"):
        rebuild_service.rebuild_index(object(), documents, index)

    assert index.read_bytes() == original
    assert not list(tmp_path.glob("rebuild_*.tmp"))


def test_bad_document_preserves_existing_index(tmp_path):
    documents = tmp_path / "documents"
    documents.mkdir()

    make_document(documents, "01_notes.md", "# No sections\n")

    index = tmp_path / "embedded_chunks.json"
    original = b"existing index bytes"
    index.write_bytes(original)

    with pytest.raises(ValueError, match="No non-empty sections"):
        rebuild_service.rebuild_index(object(), documents, index)

    assert index.read_bytes() == original


def test_failed_validation_preserves_existing_index(tmp_path, monkeypatch):
    documents = tmp_path / "documents"
    documents.mkdir()
    make_document(documents, "01_notes.md", valid_document())

    index = tmp_path / "embedded_chunks.json"
    original = b"existing index bytes"
    index.write_bytes(original)

    monkeypatch.setattr(
        rebuild_service,
        "embed_texts",
        lambda model, texts: [[0.1, 0.2] for _ in texts],
    )

    monkeypatch.setattr(
        rebuild_service,
        "check_index_consistency",
        lambda documents_dir, index_path: {"healthy": False},
    )

    with pytest.raises(ValueError, match="failed the consistency check"):
        rebuild_service.rebuild_index(object(), documents, index)

    assert index.read_bytes() == original
    assert not list(tmp_path.glob("rebuild_*.tmp"))


def test_failed_replace_preserves_existing_index(tmp_path, monkeypatch):
    documents = tmp_path / "documents"
    documents.mkdir()
    make_document(documents, "01_notes.md", valid_document())

    index = tmp_path / "embedded_chunks.json"
    original = b"existing index bytes"
    index.write_bytes(original)

    monkeypatch.setattr(
        rebuild_service,
        "embed_texts",
        lambda model, texts: [[0.1, 0.2] for _ in texts],
    )

    def fail_replace(source, destination):
        raise OSError("Replacement failed")

    monkeypatch.setattr(rebuild_service.os, "replace", fail_replace)

    with pytest.raises(OSError, match="Replacement failed"):
        rebuild_service.rebuild_index(object(), documents, index)

    assert index.read_bytes() == original
    assert not list(tmp_path.glob("rebuild_*.tmp"))


@pytest.mark.parametrize(
    "vectors",
    [
        [],
        [[]],
        [[0.1, float("nan")]],
        [[0.1, float("inf")]],
    ],
)
def test_invalid_embeddings_preserve_existing_index(
    tmp_path,
    monkeypatch,
    vectors,
):
    documents = tmp_path / "documents"
    documents.mkdir()
    make_document(documents, "01_notes.md", valid_document())

    index = tmp_path / "embedded_chunks.json"
    original = b"existing index bytes"
    index.write_bytes(original)

    monkeypatch.setattr(
        rebuild_service,
        "embed_texts",
        lambda model, texts: vectors,
    )

    with pytest.raises(ValueError):
        rebuild_service.rebuild_index(object(), documents, index)

    assert index.read_bytes() == original