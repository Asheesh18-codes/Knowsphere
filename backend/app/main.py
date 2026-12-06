import fastapi
import os
import uuid

from sqlalchemy import create_engine, select
from sqlalchemy.exc import SQLAlchemyError
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException
from groq import Groq, GroqError
from pydantic import BaseModel, Field, field_validator
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi import File, UploadFile


from app.embedding_service import EMBEDDING_MODEL
from app.models import Document, DocumentChunk, Workspace
from app.postgres_search_service import search_postgres_chunks
from app.postgres_document_service import (list_postgres_documents, get_postgres_document, upload_postgres_document, delete_postgres_document, postgres_index_health)
from app.answer_service import generate_answer
from app.embedding_service import load_embedding_model
from app.search_service import load_embedded_chunks, search_chunks
from app.document_service import get_document_details, list_documents
from app.index_consistency import check_index_consistency
from app.indexing_service import MAX_FILE_BYTES, index_markdown_upload
from app.indexing_service import (
    MAX_FILE_BYTES,
    delete_indexed_document,
    index_markdown_upload,
)
from app.ambiguity_service import classify_question
from app.auth import router as auth_router, get_owned_workspace, OwnedWorkspaceEngine, WorkspaceAccess


app = fastapi.FastAPI(title="KnowSphere API")
app.include_router(auth_router)


@app.middleware('http')
async def private_response_cache_control(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith(('/auth/', '/workspaces', '/documents', '/index/', '/ask')):
        response.headers['Cache-Control'] = 'no-store'
    return response

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
BACKEND_DIR = Path(__file__).resolve().parent.parent


def get_search_mode() -> str:
    load_dotenv(BACKEND_DIR / ".env")

    mode = os.environ.get("KNOWSPHERE_SEARCH_MODE", "json").lower()

    if mode not in {"json", "postgres"}:
        raise HTTPException(
            status_code=503,
            detail="Search mode is not configured correctly.",
        )

    return mode


def get_dev_workspace_id() -> uuid.UUID:
    value = os.environ.get("KNOWSPHERE_DEV_WORKSPACE_ID")

    try:
        return uuid.UUID(value or "")
    except ValueError as error:
        raise HTTPException(
            status_code=503,
            detail="Development workspace is not configured correctly.",
        ) from error


@lru_cache(maxsize=1)
def get_database_engine():
    load_dotenv(BACKEND_DIR / ".env")

    url = os.environ.get("DATABASE_URL")

    if not url:
        raise HTTPException(
            status_code=503,
            detail="Database connection is not configured.",
        )

    try:
        return create_engine(url)
    except (ValueError, SQLAlchemyError) as error:
        raise HTTPException(
            status_code=503,
            detail="Database connection is not configured correctly.",
        ) from error

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(STATIC_DIR / "index.html")

@app.get("/health")
def health_check():
    return {"status": "ok"}

@app.get("/index/health")
def get_index_health(workspace_id=Depends(get_owned_workspace)):
    """Report document and index consistency without changing files."""
    try:
        if get_search_mode() == "postgres":
            return postgres_index_health(OwnedWorkspaceEngine(get_database_engine(), workspace_id), workspace_id.id)
        return check_index_consistency()
    except (OSError, ValueError, SQLAlchemyError) as error:
        raise HTTPException(
            status_code=503,
            detail="The index health check could not read or validate the index.",
        ) from error

@app.get("/documents")
def get_documents(workspace_id=Depends(get_owned_workspace)):
    try:
        if get_search_mode() == "postgres":
            return {"documents": list_postgres_documents(OwnedWorkspaceEngine(get_database_engine(), workspace_id), workspace_id.id)}
        return {"documents": list_documents()}
    except (SQLAlchemyError, ValueError) as error:
        raise HTTPException(status_code=503, detail="Document list is unavailable.") from error

@app.get("/documents/{filename}")
def get_document(filename: str, workspace_id=Depends(get_owned_workspace)):
    try:
        if get_search_mode() == "postgres":
            return get_postgres_document(OwnedWorkspaceEngine(get_database_engine(), workspace_id), workspace_id.id, filename)
        return get_document_details(filename)

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except FileNotFoundError as error:
        raise HTTPException(
            status_code=404,
            detail="Document not found.",
        ) from error

    except (OSError, UnicodeError, RuntimeError, SQLAlchemyError) as error:
        raise HTTPException(
            status_code=503,
            detail="Document details could not be loaded.",
        ) from error

class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=10)
    document_filenames: list[str] | None = Field(
        default=None,
        min_length=1,
        max_length=100,
    )

    @field_validator("question")
    @classmethod
    def question_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Question cannot be blank.")
        return value

    @field_validator("document_filenames")
    @classmethod
    def validate_document_filenames(
        cls,
        filenames: list[str] | None,
    ) -> list[str] | None:
        if filenames is None:
            return None

        for filename in filenames:
            if (
                not filename
                or not filename.strip()
                or filename != filename.strip()
                or "/" in filename
                or "\\" in filename
                or not filename.lower().endswith((".md", ".txt", ".pdf"))
                or filename.lower() == "readme.md"
            ):
                raise ValueError(
                    "Provide document filenames without paths."
                )

        if len(filenames) != len(set(filenames)):
            raise ValueError("Document filenames must be unique.")

        return filenames

@lru_cache(maxsize=1)
def get_embedding_model():
    """Load the model once per server process."""
    return load_embedding_model()


@lru_cache(maxsize=1)
def get_chunks():
    """Load JSON chunks only when JSON search is selected."""
    if get_search_mode() == "postgres":
        return []

    return load_embedded_chunks()

def get_groq_client():
    """Load the local API key and create a Groq client."""
    backend_dir = Path(__file__).resolve().parent.parent
    load_dotenv(backend_dir / ".env")

    if not os.environ.get("GROQ_API_KEY"):
        raise HTTPException(
            status_code=503,
            detail="The answer service is not configured.",
        )

    return Groq()


def select_search_chunks(
    chunks: list[dict],
    document_filenames: list[str] | None,
) -> list[dict]:
    """Select indexed chunks for the requested documents."""
    if document_filenames is None:
        return chunks

    available_documents = {
        document["filename"]
        for document in list_documents()
    }

    missing = sorted(set(document_filenames) - available_documents)

    if missing:
        raise HTTPException(
            status_code=404,
            detail={
                "message": "Selected documents were not found.",
                "filenames": missing,
            },
        )

    selected = set(document_filenames)

    filtered = [
        chunk
        for chunk in chunks
        if chunk.get("filename") in selected
    ]

    indexed_documents = {
        chunk["filename"]
        for chunk in filtered
    }

    unindexed = sorted(selected - indexed_documents)

    if unindexed:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "Selected documents have no indexed chunks.",
                "filenames": unindexed,
            },
        )

    return filtered

def select_postgres_document_ids(
    connection,
    workspace_id: uuid.UUID,
    document_filenames: list[str] | None,
) -> list[uuid.UUID] | None:
    """Resolve selected filenames inside the development workspace."""
    workspace_exists = connection.execute(
        select(Workspace.id).where(Workspace.id == workspace_id)
    ).scalar_one_or_none()
    if workspace_exists is None:
        raise HTTPException(
            status_code=503,
            detail="The configured development workspace was not found.",
        )

    if document_filenames is None:
        return None

    selected = set(document_filenames)

    rows = connection.execute(
        select(Document.id, Document.filename, Document.status)
        .where(
            Document.workspace_id == workspace_id,
            Document.filename.in_(selected),
        )
    ).all()

    documents_by_name = {
        row.filename: row
        for row in rows
    }

    missing = sorted(selected - set(documents_by_name))

    if missing:
        raise HTTPException(
            status_code=404,
            detail={
                "message": "Selected documents were not found.",
                "filenames": missing,
            },
        )

    document_ids = [row.id for row in rows]

    indexed_ids = set(
        connection.execute(
            select(DocumentChunk.document_id)
            .where(
                DocumentChunk.document_id.in_(document_ids),
                DocumentChunk.embedding_model == EMBEDDING_MODEL,
            )
            .distinct()
        ).scalars()
    )

    unavailable = sorted(
        row.filename
        for row in rows
        if row.status != "ready" or row.id not in indexed_ids
    )

    if unavailable:
        raise HTTPException(
            status_code=409,
            detail={
                "message": (
                    "Selected documents are not ready "
                    "or have no compatible indexed chunks."
                ),
                "filenames": unavailable,
            },
        )

    return document_ids

@app.post("/ask")
def ask_question(
    request: AskRequest,
    workspace_id=Depends(get_owned_workspace),
    model=Depends(get_embedding_model),
    chunks=Depends(get_chunks),
    client=Depends(get_groq_client),
):
    mode = get_search_mode()

    try:
        if mode == "json":
            search_scope = select_search_chunks(
                chunks,
                request.document_filenames,
            )
            postgres_document_ids = None
            workspace_id = None
        else:
            engine = OwnedWorkspaceEngine(get_database_engine(), workspace_id)

            with engine.connect() as connection:
                postgres_document_ids = select_postgres_document_ids(
                    connection,
                    workspace_id.id,
                    request.document_filenames,
                )

            search_scope = None

        classification = classify_question(client, request.question)

        if classification == "AMBIGUOUS":
            return {
                "answer": (
                    "Could you share more context about your current setup, "
                    "your goal, and the problem you are trying to solve? "
                    "Please include that context in a new question."
                ),
                "sources": [],
                "citation_warning": None,
            }

        if mode == "json":
            results = search_chunks(
                query=request.question,
                model=model,
                chunks=search_scope,
                top_k=request.top_k,
            )
        else:
            with engine.connect() as connection:
                results = search_postgres_chunks(
                    connection=connection,
                    workspace_id=workspace_id.id,
                    query=request.question,
                    model=model,
                    top_k=request.top_k,
                    document_ids=postgres_document_ids,
                )

        return generate_answer(
            client=client,
            question=request.question,
            results=results,
        )

    except SQLAlchemyError as error:
        raise HTTPException(
            status_code=503,
            detail="The search database is unavailable.",
        ) from error

    except GroqError as error:
        raise HTTPException(
            status_code=502,
            detail="The answer service could not complete the request.",
        ) from error

    except ValueError as error:
        raise HTTPException(
            status_code=502,
            detail="The answer service returned an invalid response.",
        ) from error

@app.post("/documents/upload", status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    workspace_id=Depends(get_owned_workspace),
    model=Depends(get_embedding_model),
):
    try:
        # Read one byte beyond the limit to detect oversized uploads.
        content = await file.read(MAX_FILE_BYTES + 1)

        if get_search_mode() == "postgres":
            result = upload_postgres_document(OwnedWorkspaceEngine(get_database_engine(), workspace_id), workspace_id.id, file.filename or "", content, model)
        else:
            result = index_markdown_upload(filename=file.filename or "", content=content, model=model)

        # Reload the searchable chunks on the next /ask request.
        get_chunks.cache_clear()

        return result

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error

    except (OSError, KeyError, SQLAlchemyError):
        raise HTTPException(
            status_code=500,
            detail="The document could not be indexed.",
        )

    finally:
        await file.close()


@app.delete("/documents/{filename}")
def delete_document(filename: str, workspace_id=Depends(get_owned_workspace)):
    try:
        if get_search_mode() == "postgres":
            result = delete_postgres_document(OwnedWorkspaceEngine(get_database_engine(), workspace_id), workspace_id.id, filename)
        else:
            result = delete_indexed_document(filename)
        get_chunks.cache_clear()
        return result

    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error

    except (OSError, SQLAlchemyError) as error:
        raise HTTPException(
            status_code=500,
            detail="The document could not be deleted.",
        ) from error
