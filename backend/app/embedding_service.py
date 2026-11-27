from sentence_transformers import SentenceTransformer


EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"


def load_embedding_model() -> SentenceTransformer:
    """Load the embedding model, downloading it on first use if needed."""
    return SentenceTransformer(EMBEDDING_MODEL)


def embed_texts(model: SentenceTransformer, texts: list[str]) -> list[list[float]]:
    """Generate one normalized vector per text, in the same order."""
    if not texts:
        raise ValueError("At least one text is required.")

    if any(not text.strip() for text in texts):
        raise ValueError("Embedding text cannot be empty.")

    vectors = model.encode(
        texts,
        normalize_embeddings=True,
        show_progress_bar=False,
    )

    return vectors.tolist()