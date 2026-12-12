# KnowSphere MVP specification

## 1. Product definition

KnowSphere is a multi-user knowledge workspace. Users can create private workspaces, upload documents, ask questions about their content, and inspect the passages cited in each answer.

The MVP focuses on one complete experience:

1. A user signs in.
2. The user creates or opens a workspace.
3. The user uploads a Markdown, TXT, or PDF document.
4. KnowSphere extracts, chunks, and indexes the document.
5. The user asks a question across the workspace or selected documents.
6. KnowSphere returns an answer with source references, asks for clarification, or states that the evidence is insufficient.
7. The user opens a citation to inspect the relevant passage.

## 2. MVP requirements

### Users and workspaces

- Users can sign in and sign out.
- Each workspace has an owner.
- A user can create and open their own workspaces.
- The backend checks workspace ownership on every document and search request.
- Workspace sharing and roles can be added later.

### Documents

- Accept Markdown, TXT, and PDF files.
- Display document name, type, upload date, and indexing status.
- Allow users to preview and delete their documents.
- Show a clear error when processing fails.
- Retain source metadata, including page number for PDF passages when available.

### Questions and answers

- Search all documents in the current workspace or selected documents.
- Generate an answer from retrieved passages.
- Display citation labels linked to source passages.
- Ask for clarification when necessary.
- State when the retrieved evidence is insufficient.
- Preserve the current question if a request fails.

### Quality and reliability

- Store documents, chunks, and embeddings in PostgreSQL with pgvector.
- Keep embedding and chunking versions with indexed chunks.
- Test that one user cannot access another user’s workspace or documents.
- Record evaluation results separately from development examples.
- Document the system’s limitations.

## 3. Features outside the first MVP

These remain project goals but do not block the first complete version:

- Shared workspaces and role-based access.
- DOCX, web URL, and third-party integrations.
- Hybrid search and reranking as default retrieval.
- Automated grounding review in the main answer flow.
- Background job queues and detailed processing progress.
- Agentic workflows, knowledge graphs, web search, and SQL tools.
- An evaluation dashboard. Conversation persistence has since been implemented.

## 4. Frontend screens

### Sign-in

**Purpose:** Let a user access their account.

**First actions:** Sign in, sign out, and view an authentication error.

### Workspace selection

**Purpose:** Show the user’s workspaces.

**First actions:** Create a workspace and open an existing one.

### Ask workspace

**Purpose:** Ask questions and inspect evidence.

**Layout:** Workspace navigation on the left, conversation and question input in the center, sources in a panel or drawer.

**First actions:**

- Ask across all documents or select specific documents.
- See loading, clarification, answer, and error states.
- Open a citation and inspect the source passage.
- Copy an answer.

Conversations are persisted per workspace, and recent dialogue is used to interpret follow-up questions.

### Document library

**Purpose:** Manage documents in the current workspace.

**First actions:**

- Upload supported files.
- List and search documents by name.
- See indexing status.
- Preview a document and its indexed sections.
- Delete a document after confirmation.

### Index health

**Purpose:** Show whether workspace documents are available for search.

**First actions:** Display document counts, indexing failures, and useful recovery guidance.

### Settings

**Purpose:** Show account and workspace information.

**First actions:** View the active workspace and sign out. Additional configuration can be added after the core workflow works.

## 5. Initial database schema

The exact columns and types will be finalized during implementation. All identifiers below are proposed stable IDs.

### users

- `id`
- `email`
- `password_hash`, if KnowSphere manages passwords itself
- `created_at`

If an external authentication provider is used, store its subject identifier instead of a local password hash.

### workspaces

- `id`
- `owner_id` → `users.id`
- `name`
- `created_at`

The MVP supports an owner. A membership table can be added when sharing is introduced.

### documents

- `id`
- `workspace_id` → `workspaces.id`
- `filename`
- `title`
- `file_type`
- `storage_location`
- `status`: pending, processing, ready, or failed
- `error_message`, when processing fails
- `created_at`
- `updated_at`

### document_chunks

- `id`
- `document_id` → `documents.id`
- `chunk_order`
- `heading`, when available
- `page_number`, when available
- `content`
- `embedding`
- `embedding_model`
- `chunking_version`

Each chunk belongs to a document; the document determines its workspace. Retrieval must apply the authenticated user’s workspace permissions before passages reach the language model.

### Future tables

Conversation history is implemented. Persistent evaluation runs and workspace memberships remain future work.

## 6. API requirements

Route names below are proposed and can be refined during implementation. Requests must use the authenticated user’s identity; workspace IDs supplied by a client must be checked against that identity.

| Method | Proposed route | Purpose |
|---|---|---|
| `POST` | `/auth/register` | Register a user if local authentication is chosen |
| `POST` | `/auth/login` | Sign in |
| `GET` | `/auth/me` | Return the current user |
| `GET` | `/workspaces` | List the user’s workspaces |
| `POST` | `/workspaces` | Create a workspace |
| `GET` | `/workspaces/{id}/documents` | List documents in an authorized workspace |
| `POST` | `/workspaces/{id}/documents` | Upload a document |
| `GET` | `/workspaces/{id}/documents/{document_id}` | Get document details and preview |
| `DELETE` | `/workspaces/{id}/documents/{document_id}` | Delete a document and its indexed chunks |
| `GET` | `/workspaces/{id}/index/health` | Get workspace indexing status |
| `POST` | `/workspaces/{id}/ask` | Ask across the workspace or selected documents |

### Ask request

Example:

```json
{
  "question": "What does this document say about cache invalidation?",
  "document_ids": ["document-id"],
  "top_k": 5
}
```

Omitting `document_ids` means search all documents the user is authorized to access in the workspace. An empty list is rejected so it cannot silently expand the search scope.

### Ask response

The response should distinguish an answer, clarification, and insufficient evidence. A proposed shape is:

```json
{
  "status": "answered",
  "answer": "The passage recommends invalidating the cache after an update. [S1]",
  "sources": [
    {
      "label": "S1",
      "document_id": "document-id",
      "filename": "cache-guide.md",
      "heading": "Cache invalidation",
      "page_number": null,
      "chunk_id": "chunk-id",
      "text": "Supporting passage."
    }
  ],
  "citation_warning": null
}
```

The `status` can be `answered`, `clarification_needed`, or `insufficient_evidence`. The current endpoint returns this status field and saves the outcome in conversation history.

## 7. MVP acceptance checks

The MVP is complete when:

1. Two users can sign in and create separate workspaces.
2. User A cannot list, preview, delete, or retrieve user B’s private document.
3. A user can upload Markdown, TXT, and a text-based PDF.
4. A successful upload becomes searchable; a failed upload shows an error.
5. A user can ask across a workspace or selected documents.
6. Returned sources belong to the authorized search scope.
7. Citations open the relevant passage, including a PDF page when available.
8. Clarification and insufficient-evidence responses are clear.
9. Automated tests cover the core API and isolation behavior.
10. The setup and current limitations are documented.

## 8. Verification notes

The acceptance suite exercises the authenticated browser workflow with an isolated
`knowsphere_test` database, deterministic embeddings, and a mocked answer provider.
The separate development and synthetic holdout evaluations exercise the live
retrieval and provider path; neither proves that all future answers are supported
by their citations. See `docs/MVP_ACCEPTANCE.md` for the browser acceptance record and
`evaluation/end_to_end_final.md` and `evaluation/independent_holdout/review.md`
for quality results and limitations. The
synthetic holdout was authored by the evaluator and is not an independently
authored real-world benchmark.
