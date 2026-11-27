# Document Chunking for RAG

## Why chunk?
Embedding an entire long document as one vector can blur distinct topics. Chunking creates smaller retrieval units so a query can find the relevant passage.

## Starting strategies
- **Fixed-size:** Split by token count; simple baseline.
- **Recursive / separator-aware:** Prefer paragraph and sentence boundaries, splitting further only when needed.
- **Structure-aware:** Preserve headings, sections, code blocks, tables, and page boundaries where possible.
- **Parent-child:** Retrieve a focused child chunk, then provide its larger parent section as context.

## Overlap
A small overlap can preserve context across boundaries, but too much overlap creates duplicate retrieval results, increases storage, and may crowd out distinct evidence. Treat chunk size and overlap as tunable parameters, not universal constants.

## Recommended experiment
Create a small labelled test set of questions and relevant source passages. Compare several chunk sizes and overlap values. Track whether the correct passage appears in top-k results, answer quality, latency, and token usage.

## Preserve provenance
Every chunk should retain its source document, page or heading, chunk order, and stable identifier. This makes citations and re-ingestion manageable.

## Source
Pinecone chunking strategies: https://www.pinecone.io/learn/chunking-strategies/
OpenAI retrieval guide (documents default chunking behavior): https://developers.openai.com/api/docs/guides/retrieval
