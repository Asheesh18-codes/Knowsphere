# RAG Retrieval Architecture

## The basic loop
1. **Ingest:** Accept files, extract text, validate type and size.
2. **Transform:** Clean content, preserve structure, split into chunks.
3. **Index:** Generate embeddings and store vectors plus metadata.
4. **Retrieve:** Embed the question and find relevant chunks.
5. **Augment:** Add retrieved evidence and source identifiers to the prompt.
6. **Generate:** Ask the model to answer using the evidence.
7. **Cite:** Return source names and page/section references.

## Retrieval modes
- **Keyword search:** Strong for exact terms, IDs, error codes, and names.
- **Vector search:** Strong for semantic similarity and paraphrases.
- **Hybrid search:** Combines lexical and semantic signals; useful when both exact terms and meaning matter.
- **Metadata filtering:** Restricts search to allowed owners, document types, dates, or tags.

## Authorization is part of retrieval
Apply access filters before evidence reaches the model. Do not rely on the model to decide whether a user is allowed to see a document. Re-check permissions when serving cached results.

## Answer behavior
If retrieved evidence is insufficient, the system should say so rather than inventing an answer. Keep citations tied to the exact chunks used. Separate retrieved facts from model-generated interpretation.

## Source
Microsoft overview of RAG: https://learn.microsoft.com/en-us/azure/foundry/concepts/retrieval-augmented-generation
OpenAI retrieval guide: https://developers.openai.com/api/docs/guides/retrieval
