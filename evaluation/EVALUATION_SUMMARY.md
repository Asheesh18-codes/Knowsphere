# KnowSphere evaluation summary

## Purpose

This evaluation checks whether KnowSphere can retrieve useful passages,
answer questions using the supplied documents, and provide inspectable
citations.

## Citation policy for introductory summaries

- A factual introductory sentence must include an associated citation.
- A non-factual transition, such as "Here is the distinction:",
  used only as an introduction, does not need a citation.
- Each factual bullet or paragraph must have a citation supporting its claim.
- A grouped citation is acceptable when the cited passages together support
  the associated claims.
- Citations on later bullets do not automatically cite an earlier factual
  introductory sentence.
- An uncited plain abstention is assessed separately from factual claims.

## System evaluated

- Original baseline corpus: eight Markdown documents about backend engineering and RAG.
  Some later runs also included a ninth fictional test document; the corpus
  differed across experiments.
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

In earlier runs, some answers used citation formats the checker and links
did not recognize, even when the cited passages supported the claims.
Citation normalization was added later; this observation describes the
earlier system, not a measurement of the updated version.

This was a small, manually reviewed development set. Results depend on the
current corpus and labels. The integrated V2 test split was evaluated separately after the classifier was added. Three of the six answerable questions received unnecessary clarifications; the two unanswerable questions abstained and the two ambiguous questions received clarification.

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

## PostgreSQL and JSON vector search comparison

Five development questions were run against the same imported corpus using
the same query embedding and top five results. Exact PostgreSQL cosine
search and the existing JSON semantic search returned the same five chunk
IDs in the same order for all five questions. Displayed similarity scores
matched to six decimal places.

The questions covered PostgreSQL indexes, cache stampedes, Redis ranking,
keyword and vector retrieval, and embedding metadata. This small comparison
checks retrieval equivalence for these cases; it does not establish answer
quality, measure latency, or prove equivalent rankings for all queries.
The default `/ask` flow still uses the JSON index.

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

## Grounding and citation-placement experiments

The grounding reviewer remains experimental and is not part of the default
`/ask` flow. It checks model-generated verdicts against manually labelled
answers; a valid citation label alone does not establish claim support.

| Experiment | Recorded result | Scope |
|---|---:|---|
| Revised claim-to-citation reviewer | 13/17 agreements; 4 missed issues; 0 false alarms; 0 errors | Manually labelled generated-answer development set; one abstention excluded |
| Introduction-rule reviewer | 14/17 agreements; 1 missed issue; 2 apparent false alarms; 0 errors | Same development set; stricter placement policy makes the two earlier supported labels policy-dependent |
| Synthetic grounding check | 16/16 agreements | 16 short synthetic cases; two borderline cases and two abstentions excluded |
| Natural generated-answer check | 11/14 agreements; 1 missed issue; 2 apparent false alarms | New answer wordings over familiar documents; two borderline cases and four abstentions excluded |

The natural-answer disagreements included an unsupported explanation of a
command option and a grouped-citation case. A later manual review considered
UQ-008 borderline; the original 11/14 score remains unchanged. Excluding
that case as a sensitivity check yields 11/13, not a replacement score.
The examples are small, some labels are borderline, and prompts were tuned
on development cases, so these outcomes are not estimates of general accuracy.

The placement checker was manually audited on 21 answers: the initial audit
recorded 21 correct warnings, four false transition warnings, and no manually
identified missed placement issues under the chosen policy. A later narrow
rule removed those four reviewed transition warnings on the same audit set
while retaining the GG-015 and CI-002 warnings. The rule recognizes only
specific patterns; it does not establish factuality or citation support and
has not been independently evaluated.

## Classifier and integrated-flow checks

A 20-question classifier-only check recorded 15/15 expected CLEAR and 5/5
expected AMBIGUOUS classifications, with no recorded errors. This small,
constructed set measures classification, not end-to-end answer quality.

In a separate V2 integrated test using an earlier classifier prompt, three
of six answerable questions received unnecessary clarification; both
unanswerable questions abstained and both ambiguous questions requested
clarification. The classifier prompt was revised afterward, so those results
should not be presented as a test of the revision.

Data integrity note: The original `v2_test_results.csv` had an extra
`question_type` header. It was removed and the recorded data rows were
verified unchanged. The observations above reflect the first recorded
responses and manually reviewed rows.

## Limitations

- The dataset and document collection are small.
- Results were assessed manually and involve judgment.
- The holdout set is too small to estimate general performance.
- Citation-label validation does not prove that a passage supports a claim.
- The system can still add unsupported detail or overstate source claims.
- The local semantic search scans the saved vectors rather than using
  a database.
- The application currently runs locally and is not multi-user.
- Setup has not been verified in a clean copy, and dependencies are not locked.

## Current status and next work

The `/ask` endpoint and browser interface are implemented. The document
upload, search, deletion, and re-upload lifecycle passed a manual local
check.

The grounding reviewer and citation-placement checker remain experimental.
Further work should test their behavior on broader, independently labelled
answers and measure the trade-off between missed issues, false warnings,
latency, and API usage.


## Evidence sufficiency development controls

The evidence assessment prompt was checked against 11 synthetic, labelled
question/passage cases. The latest run is recorded in `evidence_report.json`
with the model, UTC time, and dataset fingerprint. It matched 10 of 11 labels;
case E10 was marked sufficient when the label expected insufficient. The
passage says the requested value is not yet defined, so this disagreement
may also reflect whether stating that status counts as an answer. It does not
by itself demonstrate an unsupported final answer. The prompt and dataset
were revised after inspecting an earlier run; these are development controls,
not an independent test or a measure of end-to-end performance.
