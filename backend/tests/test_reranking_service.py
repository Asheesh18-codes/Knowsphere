import pytest

from app.reranking_service import rerank_chunks


def make_candidate(chunk_id, text, retrieval_score):
    return {
        "chunk_id": chunk_id,
        "filename": f"{chunk_id}.md",
        "document_title": chunk_id,
        "heading": "Notes",
        "section_order": 1,
        "text": text,
        "score": retrieval_score,
    }


class FakeReranker:
    def predict(self, pairs):
        assert len(pairs) == 2
        return [0.2, 0.9]


def test_reranks_candidates_and_preserves_retrieval_score():
    candidates = [
        make_candidate("first", "First passage", 0.04),
        make_candidate("second", "Second passage", 0.03),
    ]

    results = rerank_chunks("A question", candidates, FakeReranker(), top_k=2)

    assert [result["chunk_id"] for result in results] == ["second", "first"]
    assert results[0]["score"] == pytest.approx(0.9)
    assert results[0]["retrieval_score"] == pytest.approx(0.03)


def test_reranking_empty_candidates_returns_empty():
    assert rerank_chunks("A question", [], FakeReranker()) == []


def test_reranking_rejects_blank_query():
    with pytest.raises(ValueError, match="cannot be empty"):
        rerank_chunks(" ", [], FakeReranker())