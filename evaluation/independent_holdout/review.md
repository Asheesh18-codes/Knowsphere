# Holdout evaluation and manual review

## Method and limits

Four newly authored, fictional Markdown documents and 15 labelled questions were frozen before this run. They were not part of the earlier development corpus. The documents and labels were authored by the same assistant conducting the evaluation, so this is a fresh synthetic holdout, not an independently authored or representative real-world benchmark. No application changes were made in response to these results.

The run used registration, workspace creation, document upload, and conversation API endpoints with the real embedding model, PostgreSQL vector retrieval, and the configured Groq model. It used a temporary user and workspace inside a transaction in the local `knowsphere_test` database; the transaction was rolled back. This is an API evaluation, not a browser test. Questions and synthetic retrieved passages were sent to Groq. See `results.json` for run metadata, source passages, and the dataset/corpus fingerprints.

## Results

- 15/15 cases completed and matched the expected status.
- 10/10 answerable cases retrieved every labelled section; no scope violations or structural citation warnings were reported.
- Manual review of the 10 final answers found the cited factual claims supported by their associated passages. One answer omitted an important related condition from its labelled reference (H12, below).
- Three unanswerable questions appropriately abstained; two ambiguous questions requested clarification.

These counts are specific to this small synthetic set and one model run. The reviewer is the assistant, not an independent human reviewer, and the review does not guarantee the absence of errors.

## Case-by-case review

| ID | Manual assessment |
|---|---|
| H01 | Correct: 09:15 Saturday; S1 is the timetable. |
| H02 | Correct: eight bicycles; S1 states capacity. |
| H03 | Correct: call at least two hours before departure; S1 supports this. |
| H04 | Correct: 2–4 °C and 90–95% relative humidity; S1 supports both ranges. |
| H05 | Correct: member number, fruit type and harvest date; S1 lists all three. |
| H06 | Appropriate abstention: the supplied corpus does not state an adult ticket price. |
| H07 | Appropriate abstention: the supplied corpus does not give an electricity cost. |
| H08 | Appropriate clarification: the question lacks a concrete goal or context. |
| H09 | Appropriate clarification: the options and the user's needs are unspecified. |
| H10 | Correct: every 45 minutes; S1 supports the update interval and the wind condition. |
| H11 | Correct: 14:45 on Mondays and Thursdays; S1 supports the collection schedule and closing time. |
| H12 | Partially complete: S1 supports the wind threshold and S2 supports both choices. The answer omits the 14-calendar-day request deadline in S2 and the labelled reference. The question asked for choices, not explicitly for the deadline, but the omitted condition is useful for acting on them. |
| H13 | Correct: S1 supports minus 1 to 0 °C for pears; S3 supports the three label fields. |
| H14 | Correct: 20 consecutive minutes; S1 supports the threshold. |
| H15 | Appropriate abstention from inventing a penalty amount. S1 explicitly says the document does not define a financial penalty; mentioning that detail would have been more informative. |

H10 and H11 include an initial setup question followed by the evaluated follow-up. The setup answers were saved and their factual claims agree with the corpus, but the first runner version did not save their source mappings, so their citation-to-passage associations could not be independently checked. The runner now saves setup sources on future runs; that improvement was made after this run and does not change its results.

## Repeating the evaluation

From `backend`, with the local `knowsphere_test` database running and `TEST_DATABASE_URL` and `GROQ_API_KEY` configured:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_independent_holdout.py -q
.\.venv\Scripts\python.exe -u evaluate_independent_holdout.py
```

The runner refuses nonlocal or non-test database URLs. A repeat makes real provider calls, may incur usage charges, and overwrites `results.json` unless `--output` specifies a different path. The manual review above applies only to the saved run and should be repeated for new answers.

The runner returns a nonzero exit status if a case is missing, an API call fails, the observed status differs from its label, or a returned source is outside the holdout scope. Citation warnings and missed labelled sections remain visible in the report for review; they do not currently determine the exit status. The saved report is written before the exit status is returned.
