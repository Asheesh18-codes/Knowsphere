from app.embedding_service import load_embedding_model
from app.hybrid_search import (
    STOP_WORDS,
    fuse_rankings,
    keyword_search,
    tokenize,
)
from app.search_service import load_embedded_chunks, search_chunks


QUERY = "What is a cache stampede, and what protections are suggested?"
TARGET_FILENAME = "03_caching_patterns_guide.md"
TARGET_HEADING = "Practical safeguards"
CANDIDATE_COUNT = 20


def find_target(results):
    """Return the target's rank and result, or None if absent."""
    for rank, result in enumerate(results, start=1):
        if (
            result["filename"] == TARGET_FILENAME
            and result["heading"] == TARGET_HEADING
        ):
            return rank, result
    return None


def describe_target(name, results):
    found = find_target(results)

    if found is None:
        print(f"{name}: target not in the returned list")
        return

    rank, result = found
    print(f"{name}: rank {rank}, score {result['score']:.6f}")


def main():
    chunks = load_embedded_chunks()
    model = load_embedding_model()

    target_chunks = [
        chunk
        for chunk in chunks
        if chunk["filename"] == TARGET_FILENAME
        and chunk["heading"] == TARGET_HEADING
    ]

    if len(target_chunks) != 1:
        raise SystemExit(
            f"Expected one target chunk, found {len(target_chunks)}. "
            "Check the filename and heading."
        )

    target = target_chunks[0]

    original_terms = set(tokenize(QUERY))
    query_terms = original_terms - STOP_WORDS

    target_text = (
        f"{target['document_title']} "
        f"{target['heading']} "
        f"{target['text']}"
    )
    target_terms = set(tokenize(target_text))

    print("\nQUERY TERMS")
    print("Before stop-word filtering:", sorted(original_terms))
    print("After stop-word filtering: ", sorted(query_terms))
    print("Terms also in target:      ", sorted(query_terms & target_terms))

    semantic = search_chunks(
        QUERY, model, chunks, top_k=CANDIDATE_COUNT
    )
    keyword = keyword_search(
        QUERY, chunks, top_k=CANDIDATE_COUNT
    )

    # Keep all fused candidates so we can see the target's position
    # beyond the usual top-five cutoff.
    fused = fuse_rankings(
        [semantic, keyword],
        top_k=len(semantic) + len(keyword),
        weights=[2.0, 1.0],
    )

    print("\nTARGET RANKS")
    describe_target("Semantic candidates", semantic)
    describe_target("Keyword candidates", keyword)
    describe_target("Fused candidates", fused)

    print("\nTOP 10 FUSED RESULTS")
    for rank, result in enumerate(fused[:10], start=1):
        print(
            f"{rank}. {result['filename']} — {result['heading']} "
            f"(RRF score: {result['score']:.6f})"
        )


if __name__ == "__main__":
    main()