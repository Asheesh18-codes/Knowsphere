import re
from collections import Counter

from app.search_service import search_chunks

STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by",
    "can", "do", "does", "for", "from", "how", "in",
    "is", "it", "of", "on", "or", "should", "the",
    "to", "what", "when", "where", "which", "with",
}


def tokenize(text: str) -> list[str]:
    """Split text into lowercase words and underscore-containing identifiers."""
    return re.findall(r"[a-z0-9_]+", text.lower())


def keyword_search(query: str, chunks: list[dict], top_k: int = 10) -> list[dict]:
    """Rank chunks by the number of distinct query terms they contain."""
    if not query.strip():
        raise ValueError("Search query cannot be empty.")

    if top_k < 1:
        raise ValueError("top_k must be at least 1.")

    query_terms = set(tokenize(query)) - STOP_WORDS
    if not query_terms:
        return []

    results = []

    for chunk in chunks:
        text = f"{chunk['document_title']} {chunk['heading']} {chunk['text']}"
        counts = Counter(tokenize(text))

        # Count distinct query terms present, rather than raw repetitions.
        score = sum(1 for term in query_terms if counts[term] > 0)

        if score:
            results.append(
                {
                    "chunk_id": chunk["chunk_id"],
                    "filename": chunk["filename"],
                    "document_title": chunk["document_title"],
                    "heading": chunk["heading"],
                    "section_order": chunk["section_order"],
                    "text": chunk["text"],
                    "score": score,
                }
            )

    return sorted(
        results,
        key=lambda result: (-result["score"], result["chunk_id"]),
    )[:top_k]


def fuse_rankings(
    rankings: list[list[dict]],
    top_k: int = 5,
    rank_constant: int = 60,
    weights: list[float] | None = None,
) -> list[dict]:
    """Combine ranked lists using weighted reciprocal rank fusion."""
    if top_k < 1 or rank_constant < 1:
        raise ValueError("top_k and rank_constant must be at least 1.")

    if weights is None:
        weights = [1.0] * len(rankings)

    if len(weights) != len(rankings):
        raise ValueError("Provide one weight for each ranking.")

    if any(weight < 0 for weight in weights) or not any(weights):
        raise ValueError("Weights must be non-negative and not all zero.")

    combined = {}

    for ranking, weight in zip(rankings, weights):
        seen_in_ranking = set()

        for rank, result in enumerate(ranking, start=1):
            chunk_id = result["chunk_id"]

            if chunk_id in seen_in_ranking:
                continue
            seen_in_ranking.add(chunk_id)

            if chunk_id not in combined:
                combined[chunk_id] = {
                    **result,
                    "score": 0.0,
                }

            combined[chunk_id]["score"] += weight / (rank_constant + rank)

    return sorted(
        combined.values(),
        key=lambda result: (-result["score"], result["chunk_id"]),
    )[:top_k]


def hybrid_search(
    query: str,
    model,
    chunks: list[dict],
    top_k: int = 5,
    candidate_count: int = 20,
) -> list[dict]:
    """Retrieve semantic and keyword candidates, then fuse their rankings."""
    if top_k < 1 or candidate_count < top_k:
        raise ValueError("candidate_count must be at least top_k.")

    semantic_results = search_chunks(
        query=query,
        model=model,
        chunks=chunks,
        top_k=candidate_count,
    )

    keyword_results = keyword_search(
        query=query,
        chunks=chunks,
        top_k=candidate_count,
    )

    return fuse_rankings(
        [semantic_results, keyword_results],
        top_k=top_k,
        weights=[2.0, 1.0],
    )