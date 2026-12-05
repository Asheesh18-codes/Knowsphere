# KnowSphere

KnowSphere is a local document knowledge base that retrieves relevant
passages from Markdown files and answers questions with source citations.

## Project status

KnowSphere is a local, single-user prototype. The main application supports
Markdown upload, semantic retrieval, question answering with source passages,
and document deletion.

Hybrid search, reranking, grounding review, and citation-placement checks
are experiments; they are not part of the default `/ask` answer flow.

## Current features

- Upload and index Markdown documents.
- List and delete documents from the local knowledge base.
- Ask questions using semantic search and a Groq language model.
- Request clarification for questions classified as ambiguous.
- Inspect retrieved source passages and follow citation links.

## Architecture

```text
Markdown document -> section splitting -> local embeddings -> local JSON index
                                                                  |
Question -> ambiguity check -> semantic search <------------------+
                                      |
                                Groq answer
                                      |
                         Answer and retrieved sources
```

Questions classified as ambiguous receive a request for clarification.
The browser interface is served by the FastAPI backend.

## Requirements

- Windows with PowerShell.
- Python 3.13 was used during development; other versions have not been verified.
- A Groq API key and an account with access to the configured model.
- Internet access to install packages and download the embedding model
  on first use.

Groq requests may use API quota or incur charges. Questions are sent to Groq
for ambiguity checking; questions and retrieved passages are sent for answer
generation. The local embedding model processes document chunks and queries.

## Local setup

Open PowerShell in the project folder.

### 1. Create a Python environment

    cd backend
    py -m venv .venv

### 2. Install dependencies

    .\.venv\Scripts\python.exe -m pip install -r requirements.txt

### 3. Configure Groq

Create a file named `backend\.env` containing:

    GROQ_API_KEY=your_key_here

Replace the example value with your actual key. Do not commit `.env`
or share your key.

### 4. Prepare the document index

From the `backend` folder:

    .\.venv\Scripts\python.exe prepare_chunks.py
    .\.venv\Scripts\python.exe generate_embeddings.py

The first embedding run downloads the local model if it is not already
available. Generated files are saved in `backend\data`, which is ignored
by Git.

### 5. Start the application

    .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload

Open:

- Interface: http://127.0.0.1:8000/
- API documentation: http://127.0.0.1:8000/docs
- Health check: http://127.0.0.1:8000/health

Press Ctrl+C in the server window to stop the application.

## Run tests

### Dedicated frontend

The Next.js workspace uses the local FastAPI server at `127.0.0.1:8000`.
Start the backend as described above, then in a second terminal run:

    cd frontend
    npm install
    npm run dev

Open http://localhost:3000. This remains a local, single-user application;
document selection is a search filter and does not provide access control.

To check the frontend, run `npm run typecheck` and `npm run build` from
the `frontend` folder.

The document upload screen checks the filename, size, UTF-8 encoding, title,
and section headings before upload. Indexing happens during the upload request;
if the connection is interrupted, refresh the library and inspect the document
before attempting another upload.

### Browser lifecycle tests (local development)

These tests require Google Chrome and the migrated local `knowsphere_test`
database configured in `backend/.env` as `TEST_DATABASE_URL`. They create an
isolated workspace inside a rolled-back transaction, use deterministic test
embeddings and a mocked answer provider, and do not call Groq. Before each
test, the suite checks that the test frontend routes to the same isolated
server and workspace it reached directly; each test uses a unique filename.
Keep each of
the first two terminals open while running the tests:

```powershell
# Terminal 1, from backend
.\.venv\Scripts\python.exe -m tests.browser_test_server

# Terminal 2, from frontend
$env:KNOWSPHERE_BACKEND_URL = 'http://127.0.0.1:8001'
$env:KNOWSPHERE_NEXT_DIST_DIR = '.next-e2e'
npm run dev -- --port 3101

# Terminal 3, from frontend
npm test
npm run test:e2e
```

Stop the two test servers with Ctrl+C after the run. The browser test server
only accepts a local database named `knowsphere_test` and rolls back its test
workspace on shutdown.

From the `backend` folder:

    .\.venv\Scripts\python.exe -m pytest -q

## Document format

The current upload flow accepts Markdown files using names such as
`09_my_notes.md`: two digits, an underscore, a name, and `.md`.

Documents should contain a level-one title (`# Title`) and at least
one level-two section (`## Section`).

## Current limitations

- Local, single-user prototype; no authentication or shared workspaces.
- PostgreSQL mode uses a configured development workspace. Its documents are
  separate from the JSON index. New Markdown uploads are stored in PostgreSQL;
  imported legacy documents still preview their original local files. Deleting
  an imported document from PostgreSQL leaves that local file and JSON index
  unchanged. Neither mode is an access-control boundary.
- Markdown ingestion only.
- Document files and the generated JSON index are separate filesystem
  resources; an unexpected interruption can leave them out of sync.
- The ambiguity classifier and language model can make mistakes.
- Citation labels help locate passages but do not guarantee that a
  passage supports every claim.
- Experimental retrieval and grounding checks are not the default
  `/ask` pipeline.
- Dependency versions are not yet locked.

## Evaluation

See [the evaluation summary](evaluation/EVALUATION_SUMMARY.md) and the
`evaluation` folder for recorded retrieval, citation, and grounding
experiments.

To repeat the read-only PostgreSQL retrieval and offline citation evaluation,
start the development database and run from `backend`:

```powershell
.\.venv\Scripts\python.exe evaluate_quality.py
```

The command requires the existing local `knowsphere_dev` workspace and cached
embedding model. It writes `evaluation/quality_report.json` and
`evaluation/quality_report.md`. The question set is adapted from existing
development questions, not an independent holdout. Negative questions are
not scored as correct abstentions: vector search can return nearest passages
even when they do not answer a question. Citation-support checks use manually
labelled synthetic controls; the historical answer audit uses previous human
labels and does not evaluate a fresh model response. No Groq call is made.

To retain a baseline and flag regressions on a later run:

```powershell
Copy-Item ..\evaluation\quality_report.json ..\evaluation\quality_baseline.json
.\.venv\Scripts\python.exe evaluate_quality.py --baseline ..\evaluation\quality_baseline.json --fail-on-regression
```

Comparison requires identical dataset, control, historical-answer, corpus,
embedding model, and top-k fingerprints. A changed corpus or evaluation set
requires a new baseline. The comparison reports individual question rank and
coverage changes, scope violations, and new historical citation warnings;
an individual regression fails the gate even if aggregate scores improve.
Baselines created before matched-section and uncited-unit fingerprints were
added must be regenerated, because their case-level changes cannot be
compared reliably.
The comparison does not guarantee answer correctness.
Results are based on small datasets and should be interpreted
with their documented limitations.

The document upload, search, deletion, and re-upload lifecycle passed a
manual local check. It was not a concurrency or recovery test. The setup
instructions have not yet been verified in a clean copy.
