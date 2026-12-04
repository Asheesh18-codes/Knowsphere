import fastapi
import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException
from groq import Groq, GroqError
from pydantic import BaseModel, Field, field_validator
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi import File, UploadFile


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


app = fastapi.FastAPI(title="KnowSphere API")

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(STATIC_DIR / "index.html")

@app.get("/health")
def health_check():
    return {"status": "ok"}

@app.get("/index/health")
def get_index_health():
    """Report document and index consistency without changing files."""
    try:
        return check_index_consistency()
    except (OSError, ValueError) as error:
        raise HTTPException(
            status_code=503,
            detail="The index health check could not read or validate the index.",
        ) from error

@app.get("/documents")
def get_documents():
    return {"documents": list_documents()}

@app.get("/documents/{filename}")
def get_document(filename: str):
    try:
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

    except (OSError, UnicodeError, RuntimeError) as error:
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
                or not filename.lower().endswith(".md")
                or filename.lower() == "readme.md"
            ):
                raise ValueError(
                    "Provide Markdown filenames without paths."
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
    """Load the prepared chunks once per server process."""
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


@app.post("/ask")
def ask_question(
    request: AskRequest,
    model=Depends(get_embedding_model),
    chunks=Depends(get_chunks),
    client=Depends(get_groq_client),
):
    search_scope = select_search_chunks(
        chunks,
        request.document_filenames,
    )
    try:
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

        results = search_chunks(
            query=request.question,
            model=model,
            chunks=search_scope,
            top_k=request.top_k,
        )

        return generate_answer(
            client=client,
            question=request.question,
            results=results,
        )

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
    model=Depends(get_embedding_model),
):
    try:
        # Read one byte beyond the limit to detect oversized uploads.
        content = await file.read(MAX_FILE_BYTES + 1)

        result = index_markdown_upload(
            filename=file.filename or "",
            content=content,
            model=model,
        )

        # Reload the searchable chunks on the next /ask request.
        get_chunks.cache_clear()

        return result

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error

    except (OSError, KeyError):
        raise HTTPException(
            status_code=500,
            detail="The document could not be indexed.",
        )

    finally:
        await file.close()


@app.delete("/documents/{filename}")
def delete_document(filename: str):
    try:
        result = delete_indexed_document(filename)
        get_chunks.cache_clear()
        return result

    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error

    except OSError as error:
        raise HTTPException(
            status_code=500,
            detail="The document could not be deleted.",
        ) from error