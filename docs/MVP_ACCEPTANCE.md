# MVP acceptance record

Date: 2026-12-12 (local development)

## Scope and results

The browser suite used Chromium/Chrome against the Next.js frontend and an isolated FastAPI test server backed by the local `knowsphere_test` PostgreSQL database. The test server wraps its data in a transaction that is rolled back when it stops. It uses deterministic embeddings and a mocked answer provider.

- **13 browser tests passed**, with the opt-in live-provider test skipped in that run. Coverage included registration, sign-in/out, workspace creation and switching, a second user's denied list/preview/delete/search requests, Markdown/TXT/PDF upload and preview, selected-document retrieval, citations, deletion and deleted-source notices, failed drafts, follow-ups, clarification, insufficient evidence, upload recovery, document type/date display, and copying an answer.
- A separate **live-provider browser smoke test passed** with a fictional Markdown document, the local embedding model, PostgreSQL vector search, and Groq. It checked the answer and opened the cited passage. The test was explicitly enabled and used the same isolated test database approach.
- The strengthened PDF browser check passed separately, verifying that the displayed page number corresponds to the text in the selected cited passage.
- **213 backend tests passed** using the separate test database. **9 frontend unit tests passed**, TypeScript checks passed, and the production frontend build passed.

## Limits

The mocked browser run does not test real model classification, embedding quality, answer quality, or login rate limiting. The live browser smoke test is a single fictional example, not a comprehensive quality benchmark. The earlier 34-case development run and 15-case synthetic holdout are recorded under `evaluation/`; the holdout documents and labels were authored by the evaluator, and one reviewed answer omitted a useful 14-day deadline. Citations indicate source passages but do not guarantee that every claim is supported. Test results do not establish readiness for public deployment: email verification, password recovery, a shared rate limiter, and deployment hardening are still absent.

The document library now displays file type and the date the database record was added. For legacy imported documents, that date may differ from the original file creation or upload date.

## Cleanup regression check

After the acceptance pass, the two new acceptance tests were updated to clean up their uploaded documents in fixture teardown, including when an assertion fails. The focused acceptance and conversation browser tests passed (6 tests), including a simulated-failure cleanup check. Cleanup verifies the isolated backend identity and signs in as the test-workspace owner before deleting the named test document.
