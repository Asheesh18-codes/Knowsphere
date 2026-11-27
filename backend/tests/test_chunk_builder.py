from app.chunk_builder import build_chunks


def make_section(text="## Purpose\nOriginal text."):
    return {
        "filename": "notes.md",
        "document_title": "My Notes",
        "heading": "Purpose",
        "section_order": 1,
        "text": text,
    }


def test_same_section_produces_same_id():
    section = make_section()

    first = build_chunks([section])[0]
    second = build_chunks([section])[0]

    assert first["chunk_id"] == second["chunk_id"]
    assert len(first["chunk_id"]) == 64


def test_changed_text_produces_different_id():
    original = build_chunks([make_section()])[0]
    changed = build_chunks([make_section("## Purpose\nChanged text.")])[0]

    assert original["chunk_id"] != changed["chunk_id"]


def test_chunk_preserves_source_and_embedding_context():
    chunk = build_chunks([make_section()])[0]

    assert chunk["filename"] == "notes.md"
    assert chunk["heading"] == "Purpose"
    assert chunk["section_order"] == 1
    assert "Document: My Notes" in chunk["embedding_text"]
    assert "Original text." in chunk["embedding_text"]