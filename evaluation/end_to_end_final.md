# End-to-end evaluation

Run UTC: 2026-12-07T13:18:54.974752+00:00
Dataset SHA-256: `c34422d7934c068c8bca5ef31fedbb072abd82855bed784c0541e5edbe0c173d`
Corpus SHA-256: `c0f5cf7401248d48fc7c47ce0e4b44ad7dbceffe36a03d1a453633e451d9dad3`
Answer model: `openai/gpt-oss-20b`
Cases attempted: 34/34

Development cases, not an independent holdout. The API uses a rolled-back transaction and an isolated workspace dependency; authentication is not evaluated here. Answers and citation support require human review. Citation checks only assess structure, not entailment.

| Category | Completed | Expected status | All labelled sections retrieved | Citation issues | Errors |
|---|---:|---:|---:|---:|---:|
| ambiguous | 0/4 | 0/0 | — | 0 | 4 |
| answerable | 16/17 | 16/16 | 16/16 | 1 | 1 |
| follow_up | 0/4 | 0/0 | — | 0 | 4 |
| multi_document | 0/3 | 0/0 | — | 0 | 3 |
| unanswerable | 0/6 | 0/0 | — | 0 | 6 |

## Per-question results

| Case | Expected | Observed | All sections | Citation issue |
|---|---|---|---|---|
| V2-001 | answered | answered | True | False |
| V2-002 | answered | answered | True | False |
| V2-003 | answered | answered | True | False |
| V2-004 | answered | answered | True | False |
| V2-005 | answered | answered | True | False |
| V2-006 | answered | answered | True | False |
| V2-007 | answered | answered | True | False |
| V2-008 | answered | answered | True | False |
| V2-009 | answered | answered | True | False |
| V2-010 | answered | answered | True | False |
| V2-011 | answered | answered | True | False |
| V2-012 | answered | answered | True | False |
| V2-013 | answered | answered | True | False |
| V2-014 | answered | answered | True | True |
| V2-015 | answered | answered | True | False |
| V2-016 | answered | answered | True | False |
| V2-017 | answered | error | None | — |
| NEG-01 | insufficient_evidence | error | None | — |
| NEG-02 | insufficient_evidence | error | None | — |
| NEG-03 | insufficient_evidence | error | None | — |
| NEG-04 | insufficient_evidence | error | None | — |
| NEG-05 | insufficient_evidence | error | None | — |
| NEG-06 | insufficient_evidence | error | None | — |
| AMB-01 | clarification_needed | error | None | — |
| AMB-02 | clarification_needed | error | None | — |
| AMB-03 | clarification_needed | error | None | — |
| AMB-04 | clarification_needed | error | None | — |
| FOLLOW-01 | answered | error | None | — |
| FOLLOW-02 | answered | error | None | — |
| FOLLOW-03 | answered | error | None | — |
| FOLLOW-04 | answered | error | None | — |
| MULTI-01 | answered | error | None | — |
| MULTI-02 | answered | error | None | — |
| MULTI-03 | answered | error | None | — |

The JSON report retains questions, reference points, answers and retrieved passages for manual factual and citation-support review. Errors are not counted as successful abstentions. No correctness or groundedness score is inferred from matching status or citation syntax.
