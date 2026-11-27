import json
from pathlib import Path

from app.embedding_service import EMBEDDING_MODEL, embed_texts


BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_EMBEDDINGS_PATH = BACKEND_DIR / "data" / "embedded_chunks.json"


def load_embedded_chunks(path: Path = DEFAULT_EMBEDDINGS_PATH) -> list[dict]:
    """Load and check the prepared chunk embeddings."""
    if not path.exists():
        raise FileNotFoundError(
            f"Embedding file not found: {path}. "
            "Run generate_embeddings.py first."
        )

    chunks = json.loads(path.read_text(encoding="utf-8"))

    if not isinstance(chunks, list) or not chunks:
        raise ValueError("The embedding file must contain a non-empty list.")

    for chunk in chunks:
        if chunk.get("embedding_model") != EMBEDDING_MODEL:
            raise ValueError(
                "The stored embeddings use a different model. "
                "Regenerate them with the current model."
            )

        if not chunk.get("embedding"):
            raise ValueError(f"Missing embedding for chunk: {chunk.get('chunk_id')}")

    return chunks


def search_chunks(
    query: str,
    model,
    chunks: list[dict],
    top_k: int = 5,
) -> list[dict]:
    """Return the chunks most similar to a query."""
    if not query.strip():
        raise ValueError("Search query cannot be empty.")

    if top_k < 1:
        raise ValueError("top_k must be at least 1.")

    query_vector = embed_texts(model, [query])[0]
    results = []

    for chunk in chunks:
        vector = chunk["embedding"]

        if len(vector) != len(query_vector):
            raise ValueError(
                f"Embedding dimension mismatch for chunk: {chunk['chunk_id']}"
            )

        # Both document and query vectors are normalized, so their dot
        # product is their cosine similarity.
        score = sum(a * b for a, b in zip(query_vector, vector))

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

    return sorted(results, key=lambda result: result["score"], reverse=True)[:top_k]