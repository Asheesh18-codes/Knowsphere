import argparse
import json
from pathlib import Path

from app.embedding_service import (
    EMBEDDING_MODEL,
    embed_texts,
    load_embedding_model,
)


BACKEND_DIR = Path(__file__).resolve().parent
INPUT_PATH = BACKEND_DIR / "data" / "chunks.json"
OUTPUT_PATH = BACKEND_DIR / "data" / "embedded_chunks.json"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--limit",
        type=int,
        help="Embed only the first N chunks for a small test.",
    )
    args = parser.parse_args()

    if args.limit is not None and args.limit < 1:
        raise SystemExit("--limit must be at least 1.")

    if not INPUT_PATH.exists():
        raise SystemExit("chunks.json not found. Run prepare_chunks.py first.")

    chunks = json.loads(INPUT_PATH.read_text(encoding="utf-8"))

    if not isinstance(chunks, list) or not chunks:
        raise SystemExit("chunks.json must contain a non-empty list of chunks.")

    if args.limit is not None:
        chunks = chunks[: args.limit]

    texts = [chunk["embedding_text"] for chunk in chunks]

    print("Loading embedding model...")
    model = load_embedding_model()

    print(f"Generating embeddings for {len(chunks)} chunks...")
    vectors = embed_texts(model, texts)

    if len(vectors) != len(chunks):
        raise SystemExit("The number of vectors does not match the chunks.")

    dimensions = {len(vector) for vector in vectors}
    if len(dimensions) != 1 or 0 in dimensions:
        raise SystemExit("Embedding vectors have inconsistent dimensions.")

    embedded_chunks = [
        {
            **chunk,
            "embedding_model": EMBEDDING_MODEL,
            "embedding_dimensions": len(vector),
            "embedding": vector,
        }
        for chunk, vector in zip(chunks, vectors)
    ]

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(
        json.dumps(embedded_chunks, ensure_ascii=False),
        encoding="utf-8",
    )

    print(f"Saved {len(embedded_chunks)} embedded chunks to {OUTPUT_PATH}")
    print(f"Model: {EMBEDDING_MODEL}")
    print(f"Dimensions per vector: {len(vectors[0])}")


if __name__ == "__main__":
    main()