# Review of the first end-to-end evaluation

The original run and question set remain in `end_to_end_report.json` and `end_to_end_cases.json`. These observations concern that run, not a prediction about later runs.

| Case | Review |
|---|---|
| V2-009 | Negative-caching answer is supported by S1, but no citation was included. |
| V2-011 | Redis Stream answer is supported by S1, but no citation was included. |
| V2-014 | Chunking answer is supported by S1, but no citation was included. |
| V2-017 | Prompt-construction answer is supported by S1, but no citation was included. |
| FOLLOW-01 | The introduction lacks a citation. The last bullet cites S4 for EXPLAIN and also index write overhead and size; those latter points are in S2, not S4. The warning highlights an actual citation-support issue in addition to placement. |
| FOLLOW-02 | Cache-aside answer is supported by S1, but no citation was included. |
| FOLLOW-04 | Overlap answer is supported by S1, but no citation was included. |
| MULTI-03 | Cosine direction is supported by S1 and overlap consequences by S3; neither statement was cited. |

V2-003 produced HTTP 502. The original result did not record the endpoint's response detail, the failing stage, or the exception type, so the actual cause cannot be recovered from this report. A later success would not establish the cause. The runner now records the HTTP status, processing stage and exception type, without storing exception messages, prompts or provider errors. This distinguishes failures when they originate in the instrumented model-processing stages; it does not identify failures outside them.

The application now makes at most one further model request when an answer has missing or unknown citations, or uncited text units. It does not assign sources itself. If regeneration fails or remains structurally invalid, the original answer and warning are retained. A structurally valid citation still requires a human check that the cited passage actually supports each claim; the retry is not an entailment validator.

## Repeat runs and remaining limitation

The first full repeat, after adding bounded retries but before accepting the generator's `answer` status alias during citation regeneration, completed all 34 cases. It matched all expected statuses and retrieved all 24 labelled answerable sections; nine of 24 answered cases had citation-structure issues. An instrumented repeat of V2-003 returned `ValueError` during `assess_evidence`; after adding one bounded retry, V2-003 completed. This repeat does not establish the original 502's cause.

The final run includes the status-alias fix and uses the same dataset and corpus fingerprints. Sixteen cases completed before Groq began rejecting the model requests with its daily token limit. All 16 matched expected statuses and retrieved their labelled sections; one had a structural citation warning. The other 18 are provider errors, not passed or failed answers. A standalone limit check identified the daily token limit. Run the documented evaluation again after capacity is available to obtain a complete measurement of the final code. The output limit is not evidence of model correctness, and per-claim citation support still requires human review.

## Completed run on December 9

A later rerun replaced `end_to_end_final.json` and `end_to_end_final.md`. It used the same dataset, corpus, and answer model as the December 7 partial run and completed all 34 cases. All 34 matched their expected status, all 24 answerable cases retrieved their labelled sections, and no structural citation warnings or request errors were reported. These results do not establish answer correctness or citation support; human review remains necessary. The partial run described above is a historical observation, not the current contents of the final report.
