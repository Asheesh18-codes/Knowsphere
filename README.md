# KnowSphere

KnowSphere is a local document knowledge base that retrieves relevant
passages from Markdown, TXT, and text-based PDF files and answers questions with source citations.

## Project status

KnowSphere is a local prototype with password-based accounts and private,
owner-scoped PostgreSQL workspaces. The main application supports Markdown, TXT, and text-based PDF
upload, semantic retrieval, question answering with source passages, and
document deletion.

Hybrid search, reranking, grounding review, and citation-placement checks
are experiments; they are not part of the default `/ask` answer flow.

## Current features

- Register, sign in, sign out, and create private workspaces.
- Upload and index Markdown, TXT, and text-based PDF documents within an owned workspace.
- List and delete documents from the local knowledge base. Deleting a document
  marks its citations as deleted and removes their saved passages. Answers remain
  visible, and users can remove an answer from its conversation.
- Ask questions using semantic search and a Groq language model.
- Start and revisit private workspace conversations; follow-up questions use recent dialogue for context.
- Request clarification for questions classified as ambiguous and report when
  retrieved passages appear insufficient. Evidence assessment is model-based
  and can be wrong; the interface shows the outcome and retrieved passages.
- Inspect retrieved source passages and follow citation links.

## Architecture

```text
Document -> text extraction and chunking -> local embeddings -> PostgreSQL/pgvector
                                                                      |
Question -> ambiguity check -> owner-scoped semantic search <----------+
                                      |
                                Groq answer
                                      |
                         Answer and retrieved sources
```

Questions classified as ambiguous receive a request for clarification.
The Next.js frontend proxies API requests to the FastAPI backend.

## Requirements

- Windows with PowerShell.
- Python 3.13 was used during development; other versions have not been verified.
- PostgreSQL with the `vector` extension available, plus a database user allowed to create the extension.
- Node.js and npm for the dedicated frontend; Google Chrome is needed for the browser tests.
- A Groq API key and an account with access to the configured model.
- Internet access to install packages and download the embedding model
  on first use.

Groq requests may use API quota or incur charges. Questions are sent to Groq
for ambiguity checking; recent conversation messages are also sent when a
follow-up is rewritten, and questions and retrieved passages are sent for answer
generation. Conversation history helps interpret follow-ups but is not treated
as source evidence. The local embedding model processes document chunks and queries.

## Local setup

The authenticated workspace requires PostgreSQL with pgvector. The old JSON
index remains available to development scripts and tests, but is not exposed
through the authenticated document APIs because it has no ownership boundary.
This local authentication setup is not ready for public deployment: existing accounts were not verified retroactively, and the application lacks a shared multi-process rate limiter and production email delivery controls.

Open PowerShell in the project folder.

### 1. Create a Python environment

    cd backend
    py -m venv .venv

### 2. Install dependencies

    .\.venv\Scripts\python.exe -m pip install -r requirements.txt

### 3. Configure Groq

Create a file named `backend\.env` containing:

    GROQ_API_KEY=your_key_here
    DATABASE_URL=your_local_postgresql_connection_string
    KNOWSPHERE_SEARCH_MODE=postgres
    KNOWSPHERE_ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
    KNOWSPHERE_COOKIE_SECURE=false

For PostgreSQL, `DATABASE_URL` uses the SQLAlchemy psycopg format
`postgresql+psycopg://USER:PASSWORD@127.0.0.1:PORT/knowsphere_dev`.
Use the host port shown by `docker port knowsphere-postgres`, if using the
existing Docker container; its internal PostgreSQL port can differ from the
host port. Start Docker Desktop and the existing container first:

```powershell
docker start knowsphere-postgres
docker port knowsphere-postgres
docker exec knowsphere-postgres pg_isready -U knowsphere -d knowsphere_dev
```

These commands assume the existing container and database are already set up.
For a new installation, provision PostgreSQL with pgvector and create a local
development database and user first. Replace placeholders with your own values.
Do not commit `.env` or share your key or database credentials.

### 4. Apply database migrations

The Living Atlas review workflow requires the latest migration. It adds pending graph candidates; it does not run extraction or send documents to an external provider.

From the `backend` folder:

    .\.venv\Scripts\python.exe -m alembic upgrade head

The first upload or question downloads the local embedding model if it is not
already available. Existing database documents and workspace ownership are not
automatically changed by the migration.

In `frontend-v2`, open My Library and select **Build Atlas** on a ready document. Extraction sends each selected passage to Groq. Review the quoted evidence and full passage, then choose **Add to Atlas** or **Dismiss**. Pending candidates persist across reloads; the per-passage progress shown in the dialog lasts for that open session. If extraction stops because of a rate limit or provider error, retry the failed passage. Existing approved graph edges are not replaced by re-extraction. The older `/graph/build/chunk` endpoint now also creates review candidates instead of directly saving relationships.

### 5. Start the application

    .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload

Start the dedicated frontend in another terminal as described below, open
http://localhost:3000, and create an account and a workspace. Authentication
uses an HttpOnly session cookie and a per-session request token. For an HTTPS
deployment, set `KNOWSPHERE_COOKIE_SECURE=true` and configure the exact allowed
frontend origin. Keep local cookie settings and the development server private.

The backend also exposes:

- API documentation: http://127.0.0.1:8000/docs
- Health check: http://127.0.0.1:8000/health

Press Ctrl+C in the server window to stop the application.

### Optional: connect the imported development workspace

Existing imported documents remain in their original workspace and are not
automatically assigned to a newly registered account. After registering, review
the transfer with the workspace ID and the account email:

```powershell
.\.venv\Scripts\python.exe assign_dev_workspace.py --workspace-id 44444444-4444-4444-8444-444444444444 --email YOUR_REGISTERED_EMAIL
```

If the displayed workspace and new owner are correct, repeat the command with
`--apply`. This changes that workspace's owner; it retains its documents. The
command only accepts the local `knowsphere_dev` database.

## Optional Google sign-in with Supabase Auth

The existing local email/password sign-in remains available. Google sign-in is
optional and is enabled only when both frontend Supabase settings are present.
The backend verifies each submitted Supabase access token with the configured
Supabase Auth `/auth/v1/user` endpoint; it does not trust an unverified decoded
token. It then creates the existing KnowSphere HttpOnly session. Workspace
ownership remains enforced by KnowSphere's PostgreSQL backend.

1. Create a Supabase project and enable its Google provider. In Google Cloud,
   create a web OAuth client and configure the Supabase callback URL and your
   frontend origin as described in the [Supabase Google setup guide](https://supabase.com/docs/guides/auth/social-sign-in/auth-google).
   Add the frontend redirect `http://localhost:3000/` to Supabase's redirect
   allow list for local development. Use the exact deployed HTTPS origin in production.
2. Add the following to `backend/.env` and restart the backend:

       SUPABASE_URL=https://YOUR_PROJECT.supabase.co
       SUPABASE_PUBLISHABLE_KEY=YOUR_PUBLISHABLE_KEY

   The backend requires an HTTPS Supabase URL. Use the project's **publishable**
   key, never a service-role or secret key.
3. Create `frontend/.env.local` with the same project's public values and
   restart the Next.js server:

       NEXT_PUBLIC_SUPABASE_URL=https://YOUR_PROJECT.supabase.co
       NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=YOUR_PUBLISHABLE_KEY

   `.env.local` is ignored by Git. These `NEXT_PUBLIC_` values are visible to
   browsers. Never place Google client secrets or Supabase secret keys there.
4. A new user may choose **Continue with Google**. If the email already belongs
   to a local KnowSphere account, the user must first sign in with that account's
   password, choose **Switch workspace** if needed, and select **Connect Google
   account** on the workspace picker. Both the local session and the Google
   identity are verified before linking. This preserves the existing user ID,
   workspaces, documents, and conversations; matching email alone never links.
   A Google identity already linked elsewhere cannot be transferred silently.

Google-created accounts have no local password. Existing local passwords remain
unchanged. Sign-out revokes the KnowSphere session; the frontend clears the
Supabase browser session after the handoff. The resulting local session lasts
up to eight hours independently of subsequent provider revocation, so this
bridge is intended for local development and still needs a session-revocation
strategy and security review before public deployment. The Google OAuth flow
must be checked with an actually configured Supabase project and Google account;
mocked tests do not validate provider configuration.

## Email verification for new local accounts

New local accounts require email verification. Enter an email address on the registration screen, open the emailed single-use link within 30 minutes, choose a password, and then sign in. The password is chosen after the recipient opens the link. Existing accounts retain access. Google sign-in uses the verified provider identity. Addresses from other email providers can be verified too; Gmail is used to send the messages.

The Gmail SMTP settings documented below must be configured before local registration can send verification links. Requests return a generic response whether or not an address is already registered; check backend logs when delivery fails. Run the latest Alembic migration before using registration. Existing local accounts were created before verification was required and are not retroactively verified.

## Local password recovery (development only)

Local accounts can request a single-use reset link by email. Existing local account email addresses were not verified at registration: anyone controlling the registered mailbox can reset that account. Review ownership of existing accounts before enabling recovery. Google-only accounts continue to sign in and recover access through Google.

Configure a dedicated Gmail sender with 2-Step Verification and an app password. Add `KNOWSPHERE_SMTP_USER`, `KNOWSPHERE_SMTP_APP_PASSWORD` and `KNOWSPHERE_RESET_ORIGIN=http://localhost:3000` to `backend/.env`; never commit or share these credentials. See `backend/.env.example`. Run `python -m alembic upgrade head` using the backend virtual environment, restart the backend and frontend, then use **Forgot password?**. The link expires after 30 minutes, works once, and resets all existing local sessions. The generic response does not confirm account existence or email delivery; check backend logs if a message does not arrive. No automatic login occurs.

This SMTP and rate-limit implementation is for local development only. A durable delivery queue, distributed rate limiting, account email verification and deployment security review are needed before public use. Do not use a real Gmail password: use an app password and revoke it when no longer needed.

## Run tests

### Dedicated frontend

The Next.js workspace uses the local FastAPI server at `127.0.0.1:8000`.
Start the backend as described above, then in a second terminal run:

    cd frontend
    npm install
    npm run dev

Open http://localhost:3000. Each local account has private, owner-scoped
workspaces; document selection further narrows the search within a workspace.

To check the frontend, run `npm run typecheck` and `npm run build` from
the `frontend` folder.

The upload screen checks file names and size. TXT and Markdown must use UTF-8;
Markdown also requires a title and section headings. PDF text extraction and
validation run on the server. Indexing happens during the upload request;
if the connection is interrupted, refresh the library and inspect the document
before attempting another upload.

### Test database preparation

Use a **separate** local PostgreSQL database named `knowsphere_test` for
integration and browser tests. Create it with your PostgreSQL administrator,
using the same pgvector-capable server; do not point tests at `knowsphere_dev`.
Set `TEST_DATABASE_URL` in `backend/.env` to its own
`postgresql+psycopg://USER:PASSWORD@127.0.0.1:PORT/knowsphere_test` URL.
Apply migrations to the test database from a PowerShell session in `backend`:

```powershell
# Replace the placeholder with the test URL, not your development URL.
$env:TEST_DATABASE_URL = 'postgresql+psycopg://USER:PASSWORD@127.0.0.1:PORT/knowsphere_test'
$previousDatabaseUrl = $env:DATABASE_URL
try {
    $env:DATABASE_URL = $env:TEST_DATABASE_URL
    .\.venv\Scripts\python.exe -m alembic upgrade head
    .\.venv\Scripts\python.exe -m alembic check
} finally {
    $env:DATABASE_URL = $previousDatabaseUrl
}
```

Avoid placing real credentials in command history when possible. These commands
only migrate the database named in the URL; check it carefully before running.
The backend tests require the migrated `knowsphere_test` database.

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
workspace on shutdown. Its test-only identity endpoint clears the in-process
login throttle between cases; the browser suite therefore does not validate
rate limiting.

The optional real-provider browser smoke test uses a fictional document and
sends its question and retrieved passage to Groq. It requires an available
Groq key/quota and the local embedding model. Stop the mocked backend first,
then run the live test backend and the single test in separate terminals:

```powershell
# Terminal 1, from backend
$env:KNOWSPHERE_BROWSER_LIVE = '1'
.\.venv\Scripts\python.exe -m tests.browser_test_server

# Terminal 2, from frontend, with the test frontend still on port 3101
$env:KNOWSPHERE_BROWSER_LIVE = '1'
npm run test:e2e -- e2e/live_rag.spec.ts
```

Stop the live test backend after the check; it rolls back the test transaction.
Remove the environment variable in those terminals before running mocked tests
again. The full mocked suite skips this opt-in test by default.

From the `backend` folder:

    .\.venv\Scripts\python.exe -m pytest -q

## Delete a workspace or account

From the workspace picker, use the delete button beside a workspace and confirm to permanently remove that workspace, its database documents, indexed passages and conversations. Use **Delete account** and type `DELETE` to remove the KnowSphere account, all of its owned workspaces and sessions. These operations cannot be undone. Deleting a KnowSphere account does not delete the Google or Supabase identity; that identity can sign up again later. Legacy imported source files and the old JSON index are separate and are not removed.

## Document format

Uploads support Markdown, UTF-8 TXT, and text-based PDF files up to 1 MB.
Markdown files use names such as `09_my_notes.md` and require a level-one
title (`# Title`) and at least one non-empty level-two section (`## Section`).
TXT and PDF filenames can contain letters, numbers, spaces, periods, hyphens,
and underscores. PDFs are limited to 200 pages; password-protected or scanned
PDFs without extractable text are not supported. PDF preview shows extracted
text, and retrieved passages include their original page number. Pages with no
extractable text are listed in the upload result and preview; they may be blank
or image-only. The extracted
text is stored in PostgreSQL; the original PDF binary is not retained. New
uploads record the original file size; older documents have an unknown size.
New uploads use token-aware chunks. Documents indexed before this change must
be re-uploaded to use the new chunks and recover available upload metadata.

## Current limitations

- Local prototype with private owner-scoped workspaces; shared workspaces and
  roles are not yet supported.
- Authenticated PostgreSQL workspaces are owner-scoped and separate from the
  legacy JSON index. New uploads are stored in PostgreSQL;
  imported legacy documents still preview their original local files. Deleting
  an imported document from PostgreSQL leaves that local file and JSON index
  unchanged. The authenticated PostgreSQL routes enforce workspace ownership;
  the legacy JSON index does not provide an access-control boundary.
- Image-only scanned PDF files require OCR, which is not supported.
- Document files and the generated JSON index are separate filesystem
  resources; an unexpected interruption can leave them out of sync.
- The ambiguity classifier and language model can make mistakes.
- Citation labels help locate passages but do not guarantee that a
  passage supports every claim.
- Experimental retrieval and grounding checks are not the default
  `/ask` pipeline.
- PDF uploads preserve extracted text and page references, not the original PDF binary.
- Browser acceptance tests use deterministic embeddings and a mocked answer provider;
  live model quality is measured separately.
- Dependency versions are not yet locked.

## Evaluation

The evidence assessor uses a separate Groq call when passages are returned.
Its decision is fallible and is not an entailment guarantee. An empty authorized workspace returns insufficient evidence before loading the
embedding model or contacting Groq. The answer generator returns a validated
structured outcome; malformed assessment or generation output fails the request
rather than being silently labelled as an answer.
Existing conversation messages have no recorded outcome and are not
retroactively classified.

The synthetic evidence cases can be validated without making API calls:

```powershell
cd backend
.\.venv\Scripts\python.exe evaluate_evidence.py
```

To evaluate the current model on those synthetic cases (uses Groq quota):

```powershell
.\.venv\Scripts\python.exe evaluate_evidence.py --live --output ..\evaluation\evidence_report.json
```

These are small development cases with fixed passages, not an independent
holdout or an end-to-end measurement of retrieval and answer quality. The
assessment prompt and case set were adjusted after reviewing an initial run.
`missed_abstention` measures classification disagreements, not necessarily
an unsupported final answer. Inspect the per-case results and errors.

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
