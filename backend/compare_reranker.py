import argparse
from time import perf_counter

from app.embedding_service import load_embedding_model
from app.hybrid_search import hybrid_search
from app.reranking_service import load_reranker, rerank_chunks
from app.search_service import load_embedded_chunks, search_chunks


CANDIDATE_COUNT = 20
FINAL_COUNT = 5


def print_results(title, results):
    print(f"\n{title}")

    if not results:
        print("  No results.")
        return

    for rank, result in enumerate(results, start=1):
        print(
            f"{rank}. {result['filename']} — {result['heading']} "
            f"(score: {result['score']:.4f})"
        )


def main():
    parser = argparse.ArgumentParser(
        description="Compare semantic, hybrid, and reranked search."
    )
    parser.add_argument("query")
    args = parser.parse_args()

    if not args.query.strip():
        parser.error("The query cannot be empty.")

    chunks = load_embedded_chunks()

    print("Loading embedding model...")
    embedding_model = load_embedding_model()

    print("Loading reranker...")
    reranker = load_reranker()

    semantic = search_chunks(
        args.query,
        embedding_model,
        chunks,
        top_k=FINAL_COUNT,
    )

    # This uses your current weighted hybrid settings.
    hybrid_candidates = hybrid_search(
        args.query,
        embedding_model,
        chunks,
        top_k=CANDIDATE_COUNT,
        candidate_count=CANDIDATE_COUNT,
    )

    hybrid_top_five = hybrid_candidates[:FINAL_COUNT]

    start = perf_counter()
    reranked = rerank_chunks(
        args.query,
        hybrid_candidates,
        reranker,
        top_k=FINAL_COUNT,
    )
    rerank_seconds = perf_counter() - start

    print_results("SEMANTIC SEARCH", semantic)
    print_results("WEIGHTED HYBRID SEARCH", hybrid_top_five)
    print_results("HYBRID CANDIDATES + RERANKER", reranked)

    print(f"\nCandidates reranked: {len(hybrid_candidates)}")
    print(f"Reranking time: {rerank_seconds:.3f} seconds")
    print("Reranking time excludes model loading and candidate retrieval.")


if __name__ == "__main__":
    main()