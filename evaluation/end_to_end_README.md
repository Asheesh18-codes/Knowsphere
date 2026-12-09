# End-to-end evaluation

From `backend`, configure `DATABASE_URL` for the local `knowsphere_dev` database and `GROQ_API_KEY` in `.env`, then run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_end_to_end_evaluation.py -q
.\.venv\Scripts\python.exe -u evaluate_end_to_end.py
```

The default workspace ID is `44444444-4444-4444-8444-444444444444`; override it with `--workspace-id`. Use `--output` to choose a JSON report path; a Markdown report is written beside it. This performs real Groq calls, sends retrieved passages from the eight named guide documents to Groq, and may incur usage charges. The runner restricts retrieval to those filenames and refuses a nonlocal or non-development database. It executes the conversation API with an overridden workspace dependency and a single rolled-back transaction; it does not test sign-in or authorization.

The 34 evaluator-labelled development cases cover answerable, unanswerable, ambiguous, follow-up and multi-document requests. They are based on the same guides and include existing development cases, so they are not an independent holdout. A follow-up is scored only if its first turn succeeds. Reports identify failures separately, compare statuses to labels, check whether labelled source sections were retrieved, and check citation syntax and warnings. The source-section metric is strict: alternate valid sections are not credited without revising the labels. Status and structural citation checks do not establish factual correctness or whether a cited passage supports a claim. Review the answer, reference points and source text in the JSON report manually for those properties. Reports include document passages and should be handled accordingly. Errors and partial runs are not successful abstentions.
