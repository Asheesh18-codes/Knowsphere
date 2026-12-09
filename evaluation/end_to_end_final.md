# End-to-end evaluation

Run UTC: 2026-12-09T11:09:49.728483+00:00
Dataset SHA-256: `c34422d7934c068c8bca5ef31fedbb072abd82855bed784c0541e5edbe0c173d`
Corpus SHA-256: `c0f5cf7401248d48fc7c47ce0e4b44ad7dbceffe36a03d1a453633e451d9dad3`
Answer model: `openai/gpt-oss-20b`
Cases attempted: 34/34

Development cases, not an independent holdout. The API uses a rolled-back transaction and an isolated workspace dependency; authentication is not evaluated here. Answers and citation support require human review. Citation checks only assess structure, not entailment.

| Category | Completed | Expected status | All labelled sections retrieved | Citation issues | Errors |
|---|---:|---:|---:|---:|---:|
| ambiguous | 4/4 | 4/4 | — | 0 | 0 |
| answerable | 17/17 | 17/17 | 17/17 | 0 | 0 |
| follow_up | 4/4 | 4/4 | 4/4 | 0 | 0 |
| multi_document | 3/3 | 3/3 | 3/3 | 0 | 0 |
| unanswerable | 6/6 | 6/6 | — | 0 | 0 |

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
| V2-014 | answered | answered | True | False |
| V2-015 | answered | answered | True | False |
| V2-016 | answered | answered | True | False |
| V2-017 | answered | answered | True | False |
| NEG-01 | insufficient_evidence | insufficient_evidence | None | False |
| NEG-02 | insufficient_evidence | insufficient_evidence | None | False |
| NEG-03 | insufficient_evidence | insufficient_evidence | None | False |
| NEG-04 | insufficient_evidence | insufficient_evidence | None | False |
| NEG-05 | insufficient_evidence | insufficient_evidence | None | False |
| NEG-06 | insufficient_evidence | insufficient_evidence | None | False |
| AMB-01 | clarification_needed | clarification_needed | None | False |
| AMB-02 | clarification_needed | clarification_needed | None | False |
| AMB-03 | clarification_needed | clarification_needed | None | False |
| AMB-04 | clarification_needed | clarification_needed | None | False |
| FOLLOW-01 | answered | answered | True | False |
| FOLLOW-02 | answered | answered | True | False |
| FOLLOW-03 | answered | answered | True | False |
| FOLLOW-04 | answered | answered | True | False |
| MULTI-01 | answered | answered | True | False |
| MULTI-02 | answered | answered | True | False |
| MULTI-03 | answered | answered | True | False |

The JSON report retains questions, reference points, answers and retrieved passages for manual factual and citation-support review. Errors are not counted as successful abstentions. No correctness or groundedness score is inferred from matching status or citation syntax.
