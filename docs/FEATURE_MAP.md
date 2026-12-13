# KnowSphere feature map

Status based on the repository and recorded tests; 13 December 2026. Implemented denotes available in the local prototype, not production ready. Google integration changes are currently uncommitted and require a real-provider test.

## Core MVP

| Area | Status | What exists / remaining work |
| --- | --- | --- |
| Local accounts | Implemented | Registration, password login, logout, account deletion, HTTP-only sessions, request-token protection and origin checks. Gmail-based local password recovery is implemented for development; real email delivery still needs configuration and verification. New local accounts require email verification; legacy accounts were not retroactively verified. Production-grade shared rate limiting remains. |
| Google / Supabase login | Implemented, real provider unverified | Explicit linking to existing local users and Google sign-in via verified Supabase token; mocked integration tests pass. Configure providers and verify real login. The local session remains valid independently of provider revocation for up to eight hours. |
| Workspaces | Implemented | Create, list, switch, delete and owner-scoped access. Sharing, invitations and roles are future work. |
| Upload and processing | Implemented | Markdown, UTF-8 TXT and text-based PDF; synchronous extraction, chunking, embedding and indexing. Feedback, validation and recovery guidance. Max 1 MB and 200 PDF pages; OCR is absent. |
| Document library | Implemented | List and filename search, preview, document selection, deletion and index health. Original PDF binary is not retained. DOCX, web ingestion and third-party sources remain future work. |
| Storage and retrieval | Implemented | PostgreSQL, pgvector, model/version metadata, owner-scoped dense semantic retrieval; local all-MiniLM-L6-v2 embeddings. Legacy JSON tooling remains separate. |
| Ask and citations | Implemented | Groq answers from retrieved passages, citations with PDF page metadata when available, clarification and insufficient-evidence states. Citations do not guarantee factual support. |
| Conversations | Implemented | Workspace-scoped history and context-aware follow-ups; failed question drafts are retained. Deleted sources are marked and stored excerpts removed while answers remain visible. |
| Interface | Implemented | Next.js/React/TypeScript frontend for authentication, workspace selection, documents and conversation with source inspection. |
| Evaluation and tests | Implemented, ongoing | Unit, isolation, browser and API tests; 34-case development evaluation and 15-case synthetic holdout with manual review. The holdout was evaluator-authored; broaden real-world independent data and review. |

## Experiments and future work

- Hybrid lexical plus vector retrieval, reciprocal-rank fusion, reranking, grounding review and citation-placement checks have experimental code or evaluation; they are not the default answer pipeline. Evaluate improvements before integrating them.
- Background ingestion workers, persistent job states, granular progress and retry queues are not implemented; indexing occurs in the upload request.
- OCR for image-only PDFs, DOCX and additional file formats, URL ingestion and third-party connectors are not implemented.
- Workspace memberships, sharing, granular permissions, collaboration and organization administration are not implemented.
- Agent orchestration, knowledge graph construction/traversal, web search and SQL lookup tools shown in the inspiration diagram are future goals, not MVP features.
- Comprehensive per-query observability including latency, cost, retrieval traces and groundedness dashboards is not implemented. Evaluation scripts and reports exist separately.
- Deployment readiness remains: production auth/session hardening, external security review, backups/recovery, durable operational monitoring, dependency locking, deployment configuration and validation on a clean installation.

## Suggested next sequence

1. Configure Supabase and Google, link the existing local account and verify the nine-document workspace and a cited answer through real Google sign-in.
2. Review and commit the Supabase work and setup documentation after the real-provider test.
3. Address deployment blockers and session revocation before any public release; preserve local ownership and test isolation.
4. Broaden evaluation with independently authored documents/questions and use measurements to prioritize hybrid retrieval, reranking and grounding.

See [MVP specification](MVP_SPEC.md), [acceptance record](MVP_ACCEPTANCE.md), [setup guide](../README.md), and [evaluation summary](../evaluation/EVALUATION_SUMMARY.md).
