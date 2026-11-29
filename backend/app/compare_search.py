import argparse

from app.embedding_service import load_embedding_model
from app.hybrid_search import hybrid_search, keyword_search
from app.search_service import load_embedded_chunks, search_chunks


def print_results(title: str, results: list[dict]) -> None:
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
        description="Compare semantic, keyword, and hybrid search."
    )
    parser.add_argument("query")
    args = parser.parse_args()

    if not args.query.strip():
        parser.error("The query cannot be empty.")

    chunks = load_embedded_chunks()
    print("Loading embedding model...")
    model = load_embedding_model()

    semantic = search_chunks(args.query, model, chunks, top_k=5)
    keyword = keyword_search(args.query, chunks, top_k=5)
    hybrid = hybrid_search(args.query, model, chunks, top_k=5)

    print_results("SEMANTIC SEARCH", semantic)
    print_results("KEYWORD SEARCH", keyword)
    print_results("HYBRID SEARCH", hybrid)


if __name__ == "__main__":
    main()