# Embeddings and Vector Search

## Embeddings
An embedding is a numeric vector representing content in a way that makes semantic comparison possible. Texts with related meaning often have vectors that are close under a chosen distance or similarity measure.

## Typical pipeline
1. Normalize and prepare text.
2. Split documents into chunks.
3. Generate an embedding for each chunk.
4. Store the vector with chunk text and metadata.
5. Embed the user's query.
6. Retrieve nearest vectors, optionally with metadata filters.
7. Pass selected evidence to the language model.

## Similarity measures
- **Cosine similarity:** Compares vector direction.
- **Dot product:** Often used with normalized vectors or model-specific scoring.
- **Euclidean distance:** Measures geometric distance.

Use the metric expected by the embedding model and vector index. Do not compare vectors from incompatible embedding models or dimensions.

## Metadata matters
Store at least document_id, chunk_id, title, source, page/section, tenant or owner, and ingestion version. Metadata supports filtering, citations, updates, and deletion.

## Common failure modes
- Poor source text extraction.
- Embedding huge or tiny chunks without evaluation.
- Mixing model versions in one index.
- Retrieving semantically similar but factually irrelevant chunks.
- Forgetting tenant/permission filters.

## Source
OpenAI embeddings guide: https://developers.openai.com/api/docs/guides/embeddings
OpenAI retrieval guide: https://developers.openai.com/api/docs/guides/retrieval
