from sentence_transformers import CrossEncoder


RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L6-v2"


def load_reranker():
    """Load the reranker, downloading it on first use if necessary."""
    return CrossEncoder(RERANKER_MODEL)


def rerank_chunks(
    query: str,
    candidates: list[dict],
    reranker,
    top_k: int = 5,
) -> list[dict]:
    """Rerank retrieved passages against a query."""
    if not query.strip():
        raise ValueError("Query cannot be empty.")

    if top_k < 1:
        raise ValueError("top_k must be at least 1.")

    if not candidates:
        return []

    pairs = [
        (
            query,
            f"Document: {candidate['document_title']}\n"
            f"Section: {candidate['heading']}\n\n"
            f"{candidate['text']}",
        )
        for candidate in candidates
    ]

    scores = reranker.predict(pairs)

    if len(scores) != len(candidates):
        raise ValueError("Reranker returned an unexpected number of scores.")

    ranked = [
        {
            **candidate,
            # Keep the earlier retrieval score for inspection.
            "retrieval_score": candidate["score"],
            "score": float(score),
        }
        for candidate, score in zip(candidates, scores)
    ]

    return sorted(
        ranked,
        key=lambda result: (-result["score"], result["chunk_id"]),
    )[:top_k]