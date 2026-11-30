from app.hybrid_search import fuse_rankings, keyword_search
import pytest

def make_chunk(chunk_id, text):
    return {
        "chunk_id": chunk_id,
        "filename": f"{chunk_id}.md",
        "document_title": chunk_id,
        "heading": "Notes",
        "section_order": 1,
        "text": text,
    }


def test_keyword_search_finds_exact_identifier():
    chunks = [
        make_chunk("first", "This section discusses JSONB indexes."),
        make_chunk("second", "This section discusses caching."),
    ]

    results = keyword_search("JSONB", chunks)

    assert [result["chunk_id"] for result in results] == ["first"]


def test_fusion_rewards_result_found_in_both_rankings():
    shared = make_chunk("shared", "Shared passage")
    first_only = make_chunk("first", "First passage")
    second_only = make_chunk("second", "Second passage")

    results = fuse_rankings(
        [
            [shared, first_only],
            [shared, second_only],
        ],
        top_k=3,
    )

    assert results[0]["chunk_id"] == "shared"
    assert len({result["chunk_id"] for result in results}) == 3


def test_keyword_search_returns_empty_when_nothing_matches():
    chunks = [make_chunk("first", "Database indexes")]

    assert keyword_search("nonexistentterm", chunks) == []

def test_keyword_search_ignores_common_query_words():
    chunks = [
        make_chunk("relevant", "GIN is useful for JSONB."),
        make_chunk("unrelated", "The application is ready for use."),
    ]

    results = keyword_search("What is useful for JSONB?", chunks)

    assert results[0]["chunk_id"] == "relevant"
    assert all(result["chunk_id"] != "unrelated" for result in results)


def test_keyword_search_returns_empty_for_only_stop_words():
    chunks = [make_chunk("first", "The document is ready.")]

    assert keyword_search("what is the", chunks) == []


def test_keyword_search_keeps_underscore_identifiers():
    chunks = [
        make_chunk("relevant", "Filter documents by owner_id."),
        make_chunk("unrelated", "This document discusses caching."),
    ]

    results = keyword_search("owner_id", chunks)

    assert [result["chunk_id"] for result in results] == ["relevant"]


def test_fusion_rejects_wrong_number_of_weights():
    first = make_chunk("first", "A passage")

    with pytest.raises(ValueError, match="one weight for each ranking"):
        fuse_rankings([[first]], weights=[2.0, 1.0])

def test_weights_change_the_relative_fusion_scores():
    semantic_only = make_chunk("semantic-only", "Semantic passage")
    keyword_only = make_chunk("keyword-only", "Keyword passage")

    results = fuse_rankings(
        [
            [semantic_only],
            [keyword_only],
        ],
        top_k=2,
        weights=[2.0, 1.0],
    )

    assert results[0]["chunk_id"] == "semantic-only"
    assert results[0]["score"] == pytest.approx(2 / 61)
    assert results[1]["score"] == pytest.approx(1 / 61)