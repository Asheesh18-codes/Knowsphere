import pytest

from app.search_service import search_chunks


class FakeVectors:
    def tolist(self):
        # The query points in the first dimension.
        return [[1.0, 0.0]]


class FakeModel:
    def encode(self, texts, *, normalize_embeddings, show_progress_bar):
        return FakeVectors()


def make_chunk(chunk_id, embedding):
    return {
        "chunk_id": chunk_id,
        "filename": "notes.md",
        "document_title": "Notes",
        "heading": chunk_id,
        "section_order": 1,
        "text": f"Text for {chunk_id}",
        "embedding": embedding,
    }


def test_ranks_most_similar_chunk_first():
    chunks = [
        make_chunk("less-relevant", [0.0, 1.0]),
        make_chunk("more-relevant", [1.0, 0.0]),
    ]

    results = search_chunks("test query", FakeModel(), chunks, top_k=2)

    assert [result["chunk_id"] for result in results] == [
        "more-relevant",
        "less-relevant",
    ]
    assert results[0]["score"] == pytest.approx(1.0)


def test_rejects_empty_query():
    with pytest.raises(ValueError, match="cannot be empty"):
        search_chunks("  ", FakeModel(), [])


def test_rejects_dimension_mismatch():
    chunks = [make_chunk("bad-vector", [1.0, 0.0, 0.0])]

    with pytest.raises(ValueError, match="dimension mismatch"):
        search_chunks("test query", FakeModel(), chunks)