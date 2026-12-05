"""Local single-workspace PostgreSQL document management."""
import math
import uuid
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.chunk_builder import build_chunks
from app.embedding_service import EMBEDDING_MODEL, embed_texts
from app.indexing_service import DOCUMENTS_DIR, FILENAME_PATTERN, MAX_FILE_BYTES
from app.models import Document, DocumentChunk, Workspace
from app.section_splitter import split_markdown_sections


def _workspace(connection, workspace_id):
    if connection.execute(select(Workspace.id).where(Workspace.id == workspace_id)).scalar_one_or_none() is None:
        raise ValueError("The configured development workspace was not found.")


def _source(row):
    if row.source_content is not None:
        return row.source_content
    # Imported legacy rows reference the original files; never follow a path
    # outside the active document folder.
    root = DOCUMENTS_DIR.resolve()
    path = Path(row.storage_location).resolve()
    if path.parent != root or path.name != row.filename or not path.is_file():
        raise FileNotFoundError("The imported document source is unavailable.")
    return path.read_text(encoding="utf-8").strip()


def list_postgres_documents(engine, workspace_id):
    with engine.connect() as con:
        _workspace(con, workspace_id)
        rows = con.execute(select(Document).where(Document.workspace_id == workspace_id).order_by(Document.filename)).mappings().all()
        # A Core connection returns column mappings, not ORM instances.
        return [{"filename": r["filename"], "size_bytes": len((r["source_content"] or "").encode("utf-8")), "status": r["status"]} for r in rows]


def postgres_index_health(engine, workspace_id):
    with engine.connect() as con:
        _workspace(con, workspace_id)
        rows = con.execute(select(Document.filename, Document.status, func.count(DocumentChunk.id)).outerjoin(DocumentChunk, DocumentChunk.document_id == Document.id).where(Document.workspace_id == workspace_id).group_by(Document.id)).all()
    unavailable = sorted(r.filename for r in rows if r.status != 'ready' or r[2] == 0)
    return {"healthy": not unavailable, "document_count": len(rows), "chunk_count": sum(r[2] for r in rows), "documents_without_chunks": unavailable, "missing_documents": [], "duplicate_chunk_ids": [], "invalid_chunks": []}


def get_postgres_document(engine, workspace_id, filename):
    if not filename or '/' in filename or '\\' in filename or not filename.lower().endswith('.md') or filename.lower() == 'readme.md':
        raise ValueError("Invalid document filename.")
    from types import SimpleNamespace
    with engine.connect() as con:
        _workspace(con, workspace_id)
        row = con.execute(select(Document).where(Document.workspace_id == workspace_id, Document.filename == filename)).mappings().first()
        if row is None:
            raise FileNotFoundError("Document not found.")
        doc = SimpleNamespace(**row)
        headings = con.execute(select(DocumentChunk.heading).where(DocumentChunk.document_id == doc.id).order_by(DocumentChunk.chunk_order)).scalars().all()
        return {"filename": doc.filename, "title": doc.title, "content": _source(doc), "chunk_count": len(headings), "indexed_headings": [heading or "" for heading in headings]}


def upload_postgres_document(engine, workspace_id, filename, content, model):
    if not FILENAME_PATTERN.fullmatch(filename):
        raise ValueError("Use a filename such as 09_my_notes.md.")
    if not content or len(content) > MAX_FILE_BYTES:
        raise ValueError("The file must be non-empty and no larger than 1 MB.")
    try:
        text = content.decode('utf-8').strip()
    except UnicodeDecodeError as error:
        raise ValueError("The Markdown file must use UTF-8 encoding.") from error
    title = next((line[2:].strip() for line in text.splitlines() if line.startswith('# ') and line[2:].strip()), None)
    if not title:
        raise ValueError("The document needs a level-one title.")
    chunks = build_chunks(split_markdown_sections({"filename": filename, "title": title, "content": text}))
    if not chunks:
        raise ValueError("The document has no non-empty ## sections.")
    vectors = embed_texts(model, [chunk['embedding_text'] for chunk in chunks])
    if len(vectors) != len(chunks) or any(len(v) != 384 or not any(v) or any(not math.isfinite(x) for x in v) for v in vectors):
        raise ValueError("Embedding vectors are invalid.")
    document_id = uuid.uuid4()
    try:
        with engine.begin() as con:
            _workspace(con, workspace_id)
            con.execute(Document.__table__.insert().values(id=document_id, workspace_id=workspace_id, filename=filename, title=title, file_type='markdown', storage_location='database', source_content=text, status='ready'))
            con.execute(DocumentChunk.__table__.insert(), [{"id": uuid.uuid4(), "document_id": document_id, "source_chunk_id": c['chunk_id'], "chunk_order": c['section_order'], "heading": c['heading'], "content": c['text'], "embedding_text": c['embedding_text'], "embedding": v, "embedding_model": EMBEDDING_MODEL, "chunking_version": c['chunking_version']} for c, v in zip(chunks, vectors)])
    except IntegrityError as error:
        if getattr(error.orig, 'sqlstate', None) == '23505':
            raise ValueError("A document with this filename already exists.") from error
        raise
    return {"filename": filename, "status": "ready", "chunks_added": len(chunks)}


def delete_postgres_document(engine, workspace_id, filename):
    if not FILENAME_PATTERN.fullmatch(filename):
        raise ValueError("Invalid document filename.")
    with engine.begin() as con:
        _workspace(con, workspace_id)
        row = con.execute(select(Document.id).where(Document.workspace_id == workspace_id, Document.filename == filename).with_for_update()).first()
        if row is None:
            raise FileNotFoundError("Document not found.")
        count = con.execute(select(func.count()).select_from(DocumentChunk).where(DocumentChunk.document_id == row.id)).scalar_one()
        con.execute(Document.__table__.delete().where(Document.id == row.id))
    # Legacy imported files are intentionally not deleted: JSON mode uses them.
    return {"filename": filename, "chunks_removed": count, "status": "deleted"}
