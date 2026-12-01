# KnowSphere evaluation summary

## Purpose

This evaluation checks whether KnowSphere can retrieve useful passages,
answer questions using the supplied documents, and provide inspectable
citations.

## Citation policy for introductory summaries

- A factual introductory sentence must include an associated citation.
- A non-factual transition, such as "The notes describe two checks:",
  used only as an introduction, does not need a citation.
- Each factual bullet or paragraph must have a citation supporting its claim.
- A grouped citation is acceptable when the cited passages together support
  the associated claims.
- Citations on later bullets do not automatically cite an earlier factual
  introductory sentence.
- An uncited plain abstention is assessed separately from factual claims.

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

## V2 development evaluation

The V2 development set contained 20 questions: 17 answerable,
one unanswerable, and two ambiguous.

For the 17 answerable questions, all three retrieval methods returned
at least one labelled relevant section in the top five for every question.

| Method | Hit at 5 | First labelled section at rank 1 |
|---|---:|---:|
| Semantic | 17/17 | 13/17 |
| Weighted hybrid | 17/17 | 17/17 |
| Hybrid + reranker | 17/17 | 15/17 |

### Ambiguity-check call metrics

| Measure | Result |
|---|---:|
| Successful calls | 10/10 |
| Median latency | 0.519 seconds |
| Latency range | 0.346–0.840 seconds |
| Average prompt tokens | 156.4 per call |
| Average completion tokens | 100 per call |
| Average total tokens | 256.4 per call |

Semantic-based answer generation produced 18 answers marked good and two
marked partial. V2-012 omitted the query-embedding step despite retrieving
the relevant passage. V2-019 gave general advice without clarifying the
ambiguous request.

The system appropriately abstained on the unanswerable V2-018 question.
V2-020 received conditional guidance, while V2-019 needs improvement.

Some answers used citation labels in a bracket format that the current
checker and clickable links did not recognize, even when the cited
passages supported the claims.

This was a small, manually reviewed development set. Results depend on the
current corpus and labels. The test split has not yet been evaluated.

## Revised ambiguity classifier

A revised classifier was checked on seven previously used development
questions. In the captured runs, four clear answerable questions received
direct supported answers, one clear but unanswerable question abstained,
and two ambiguous questions received clarification.

The first V2-001 output could not be captured because of a console
encoding error; its successful result was a rerun. Clarifications remain
generic. These checks are not an independent evaluation and do not
establish the rate of unnecessary clarification on unseen questions.

## Improvements tested

The answer instruction was updated to request citations beside factual
claims and discourage unsupported explanations. The citation checker
was also updated to recognize individual and grouped source labels and
warn about unknown labels.

On repeated Q-013 and Q-014 runs, answers were complete, but citation
placement and grounding still varied. Some answers made claims broader
than the retrieved source supported.

## Retrieval and reranking experiment

As a focused investigation of retrieval behavior, we compared three
methods on six development questions:

1. Semantic search.
2. Weighted hybrid search.
3. Weighted hybrid search followed by cross-encoder reranking.

The hybrid method combined the semantic and keyword rankings using
reciprocal rank fusion (RRF), with semantic weight 2 and keyword weight
1. The reranker processed the top 20 weighted-hybrid passages and
returned the five highest-scoring passages. Semantic search remained the
default for the application.

The reranker was `cross-encoder/ms-marco-MiniLM-L6-v2`. Retrieval
comparison was based on whether labelled sections appeared in the final
top five passages.

| Method | At least one expected section | First expected section at rank 1 | All expected sections |
|---|---:|---:|---:|
| Semantic | 6/6 | 6/6 | 6/6 |
| Weighted hybrid | 6/6 | 6/6 | 5/6 |
| Hybrid + reranker | 6/6 | 5/6 | 6/6 |

Semantic search retrieved at least one expected section and all
expected sections for every question in this set. It also ranked the
first expected section at rank 1 for all six questions.

Weighted hybrid retrieved at least one expected section for all six
questions and ranked the first expected section first in all six cases.
It missed one expected section within the top five for Q-009:
`Practical safeguards` appeared at rank 13 in the candidate list.

Reranking restored complete top-five coverage for Q-009: it moved
`Practical safeguards` to rank 5 and retained the first labelled section
in the final five. However, reranking reduced rank-1 placement for the
first expected section on one of the six questions, from 6/6 to 5/6.

The reranking-only measurements for the six questions ranged from 0.860
to 1.266 seconds, averaging approximately 1.08 seconds per question.
These measurements excluded model loading and candidate retrieval and
were taken once per question.

On this small set, reranking improved coverage over weighted hybrid but
did not improve coverage or rank-1 placement over semantic search. It
also added processing time. Semantic search therefore remains the default
retrieval method pending a larger, independent evaluation.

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