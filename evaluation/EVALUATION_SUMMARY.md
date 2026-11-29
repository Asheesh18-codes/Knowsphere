# KnowSphere evaluation summary

## Purpose

This evaluation checks whether KnowSphere can retrieve useful passages,
answer questions using the supplied documents, and provide inspectable
citations.

## System evaluated

- Corpus: eight Markdown documents about backend engineering and RAG.
- Retrieval: semantic search over document-section embeddings.
- Embedding model: sentence-transformers/all-MiniLM-L6-v2.
- Answer generation: Groq API.
- Results returned: top five retrieved passages.
- Evaluation: manual review of retrieval, answers, and citations.

## Development baseline

The development set contained 20 questions: 18 answerable and two
unanswerable.

- Retrieval hit rate at 5: 18/18 answerable questions.
- First relevant passage at rank 1: 18/18 answerable questions.
- Answers marked good: 19/20.
- Fully supported citations: 13/18 answerable questions.
- Both unanswerable questions were marked as correctly handled.

A retrieval hit means at least one labelled relevant passage appeared
in the top five. It does not guarantee that every passage needed for
a complete answer was retrieved.

## Improvements tested

The answer instruction was updated to request citations beside factual
claims and discourage unsupported explanations. The citation checker
was also updated to recognize individual and grouped source labels and
warn about unknown labels.

On repeated Q-013 and Q-014 runs, answers were complete, but citation
placement and grounding still varied. Some answers made claims broader
than the retrieved source supported.

## Holdout check

The holdout set contained five questions: four answerable and one
unanswerable.

- Retrieval hit rate at 5: 4/4 answerable questions.
- First relevant passage at rank 1: 4/4 answerable questions.
- Answers marked good: 5/5.
- Citations marked supported: 4/4 answerable questions.
- The unanswerable question was answered without inventing a cost.
- Both expected passages for the multi-passage question were retrieved.

Three attempts encountered a Windows console encoding error and were
rerun. Since the answer may have been generated before the printing
error, those successful outputs may not represent the first generation.

## Limitations

- The dataset and document collection are small.
- Results were assessed manually and involve judgment.
- The holdout set is too small to estimate general performance.
- Citation-label validation does not prove that a passage supports a claim.
- The system can still add unsupported detail or overstate source claims.
- The local semantic search scans the saved vectors rather than using
  a database.
- The application currently runs locally and is not multi-user.

## Next step

Expose the existing retrieval and answer-generation flow through a
FastAPI endpoint, then evaluate it with the same development questions.