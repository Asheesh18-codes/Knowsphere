from app.embedding_service import load_embedding_model
from app.rebuild_service import rebuild_index


def main() -> int:
    print("Stop the FastAPI server before running this command.")
    print("Loading embedding model...")

    try:
        model = load_embedding_model()

        print("Building and validating the replacement index...")
        result = rebuild_index(model)

    except Exception as error:
        print(f"Rebuild failed: {type(error).__name__}: {error}")
        print(
            "The replacement was not completed. "
            "Check the error before trying again."
        )
        return 1

    print("\nINDEX REBUILD COMPLETE")
    print(f"Documents: {result['document_count']}")
    print(f"Chunks: {result['chunk_count']}")
    print(f"Embedding model: {result['embedding_model']}")
    print(f"Embedding dimensions: {result['embedding_dimensions']}")

    print("\nChunks per document:")
    for filename, count in result["documents"].items():
        print(f"  {filename}: {count}")

    print(f"\nIndex: {result['index_path']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())