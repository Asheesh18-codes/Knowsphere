import argparse

from app.embedding_service import load_embedding_model
from app.search_service import load_embedded_chunks, search_chunks


def main():
    parser = argparse.ArgumentParser(description="Search KnowSphere documents.")
    parser.add_argument("query", help="The question or phrase to search for.")
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()

    if not args.query.strip():
        parser.error("The query cannot be empty.")

    if args.top_k < 1:
        parser.error("--top-k must be at least 1.")

    try:
        chunks = load_embedded_chunks()
        print("Loading embedding model...")
        model = load_embedding_model()
        results = search_chunks(args.query, model, chunks, top_k=args.top_k)
    except (OSError, ValueError) as error:
        raise SystemExit(f"Search failed: {error}") from error

    print(f"\nTop {len(results)} results for: {args.query}\n")

    for index, result in enumerate(results, start=1):
        print(f"{'=' * 60}")
        print(f"Result {index} | Similarity: {result['score']:.4f}")
        print(f"Document: {result['document_title']}")
        print(f"File: {result['filename']}")
        print(f"Section: {result['heading']}")
        print(f"Chunk ID: {result['chunk_id']}")
        print()
        print(result["text"])
        print()


if __name__ == "__main__":
    main()