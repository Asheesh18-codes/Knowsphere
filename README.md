# KnowSphere

KnowSphere is a local document knowledge base that retrieves relevant
passages from Markdown files and answers questions with source citations.

## Current features

- Upload and index Markdown documents.
- List and delete documents from the local knowledge base.
- Ask questions using semantic search and a Groq language model.
- Request clarification for questions classified as ambiguous.
- Inspect retrieved source passages and follow citation links.

The current application is intended for local, single-user use.

## How it works

1. Markdown documents are split into sections.
2. A local Sentence Transformers model creates embeddings for the sections.
3. Semantic search retrieves passages relevant to a question.
4. Groq generates an answer using the retrieved passages.
5. The interface displays the answer and retrieved sources.

The repository also contains experiments for hybrid search, reranking,
grounding review, and citation-placement warnings. Those experiments
are separate from the default `/ask` flow.

## Requirements

- Windows with PowerShell.
- Python 3.10 or newer.
- A Groq API key and an account with access to the configured model.
- Internet access to install packages and download the embedding model
  on first use.

Groq requests may use API quota or incur charges. Retrieved question and
passage text is sent to Groq for answer generation.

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

From the `backend` folder:

    .\.venv\Scripts\python.exe -m pytest -q

## Document format

The current upload flow accepts Markdown files using names such as
`09_my_notes.md`: two digits, an underscore, a name, and `.md`.

Documents should contain a level-one title (`# Title`) and at least
one level-two section (`## Section`).

## Current limitations

- Local, single-user prototype; no authentication or shared workspaces.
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

See the `evaluation` folder for the project’s recorded retrieval,
citation, and grounding experiments. Results are based on small datasets
and should be interpreted with their documented limitations.