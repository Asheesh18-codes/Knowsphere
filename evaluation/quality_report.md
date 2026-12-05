# KnowSphere quality evaluation

Run (UTC): 2026-12-05T19:13:35.396881+00:00
Corpus fingerprint: `9ac3773f18ef3aede98ea6cf1b9b30a7be89e276028118274ede5e710e21d4fb`
Dataset fingerprint: `2963634334b121901d272f2b0244ab77f53acf7943d3fcf60ff1d86a8b079487`
Embedding model: `sentence-transformers/all-MiniLM-L6-v2`; top k: 5

## Retrieval

| Metric | Result |
|---|---:|
| Answerable cases | 20 |
| Hit at 5 | 100.0% |
| First relevant at rank 1 | 80.0% |
| MRR at 5 | 0.879 |
| All labelled sections found | 100.0% |
| Scope violations | 0 |
| Negative cases (not scored for abstention) | 2 |

## Citation controls

7/7 labelled synthetic controls matched their expected issues.
Unsupported-citation checks use manually labelled supporting passages for these fixed single-claim controls. They do not determine entailment for new answers.

## Per-question results

| Case | Scope | First relevant rank | All labelled sections |
|---|---|---:|---|
| V2-001 | all | 2 | yes |
| V2-002 | all | 1 | yes |
| V2-003 | all | 1 | yes |
| V2-004 | all | 1 | yes |
| V2-005 | all | 1 | yes |
| V2-006 | all | 1 | yes |
| V2-007 | all | 1 | yes |
| V2-008 | all | 1 | yes |
| V2-009 | all | 1 | yes |
| V2-010 | all | 2 | yes |
| V2-011 | all | 1 | yes |
| V2-012 | all | 1 | yes |
| V2-013 | all | 1 | yes |
| V2-014 | all | 1 | yes |
| V2-015 | all | 3 | yes |
| V2-016 | all | 4 | yes |
| V2-017 | all | 1 | yes |
| V2-018 | all | not scored | not scored |
| V2-003-SCOPED | selected | 1 | yes |
| V2-007-SCOPED | selected | 1 | yes |
| V2-014-SCOPED | selected | 1 | yes |
| SCOPE-NO-EVIDENCE | selected | not scored | not scored |

Negative questions are exploratory: vector search always returns nearest neighbours; no answer or abstention quality is inferred from retrieval alone.
The mock answer provider checks citation plumbing, not live model answer quality. Existing V2 labels are development data, not an independent holdout.

## Historical human-reviewed answers

20 previously captured answers were audited for citation structure. These labels describe historical outputs and are not a fresh evaluation of the current model.
Human labels: 12 supported; 2 need review; 2 borderline; 4 abstentions.
Structural warnings: 0 answers with unknown labels; 3 answers with potentially uncited units.
Citation placement is heuristic; structural warnings do not establish whether a claim is factually supported.
