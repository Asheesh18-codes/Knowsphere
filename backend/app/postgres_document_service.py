"""Local single-workspace PostgreSQL document management."""
import math
import re
import uuid

from pathlib import Path
from app.graph_service import cleanup_orphan_graph, lock_graph_workspace
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.chunk_builder import build_chunks
from app.embedding_service import EMBEDDING_MODEL, embed_texts
from app.indexing_service import DOCUMENTS_DIR, FILENAME_PATTERN, MAX_FILE_BYTES
from app.models import Document, DocumentChunk, Workspace, Conversation, ConversationMessage
from app.section_splitter import split_markdown_sections


def _valid_filename(filename):
    return bool(FILENAME_PATTERN.fullmatch(filename) or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,180}\.(?:txt|pdf)", filename, re.IGNORECASE))


def tokenize_document_sections(sections, model):
    """Split sections with the embedding tokenizer, preserving page and text offsets."""
    tokenizer = model.tokenizer
    limit = model.max_seq_length
    if not limit or limit < 16:
        raise ValueError('The embedding model has an invalid token limit.')
    output = []
    for section in sections:
        text = section['text']
        prefix = f"Document: {section['document_title']}\nSection: {section['heading']}\n\n"
        prefix_length = len(tokenizer(prefix, truncation=False)['input_ids'])
        budget = limit - prefix_length - 2
        if budget < 1:
            raise ValueError('The document title or heading is too long to index.')
        offsets = tokenizer(text, add_special_tokens=False, return_offsets_mapping=True, truncation=False)['offset_mapping']
        offsets = [(start, end) for start, end in offsets if end > start]
        start = 0
        while start < len(offsets):
            end = min(start + budget, len(offsets))
            while end > start:
                # Include whitespace between tokens while preserving the original text.
                left = 0 if start == 0 else offsets[start][0]
                right = len(text) if end == len(offsets) else offsets[end - 1][1]
                part = text[left:right].strip()
                if part and len(tokenizer(prefix + part, truncation=False)['input_ids']) <= limit:
                    break
                end -= 1
            if end == start:
                raise ValueError('The document cannot fit within the embedding model token limit.')
            output.append({**section, 'section_order': len(output) + 1, 'text': part})
            if end == len(offsets):
                break
            overlap = min(32, max(0, (end - start) // 4))
            start = end - overlap
    return output


def _parse_document(filename, content):
    extension = Path(filename).suffix.lower()
    title = Path(filename).stem
    if extension == '.pdf':
        import pymupdf
        try:
            with pymupdf.open(stream=content, filetype='pdf') as pdf:
                if pdf.needs_pass:
                    raise ValueError('Password-protected PDFs are not supported.')
                if len(pdf) > 200:
                    raise ValueError('PDFs may contain at most 200 pages.')
                pages = [(number + 1, page.get_text('text').strip()) for number, page in enumerate(pdf)]
        except ValueError:
            raise
        except Exception as error:
            raise ValueError('The PDF is invalid or could not be read.') from error
        if any('\x00' in text for _, text in pages):
            raise ValueError('The PDF contains unsupported null characters.')
        if not any(text for _, text in pages):
            raise ValueError('The PDF contains no extractable text. Scanned PDFs require OCR, which is not supported yet.')
        missing_pages = [page for page, text in pages if not text]
        source = '\n\n'.join(f"--- Page {page} ---\n{text or '[No extractable text on this page]'}" for page, text in pages)
        sections = []
        for page, text in pages:
            if text:
                sections.append({'filename':filename, 'document_title':title, 'heading':f'Page {page}', 'section_order':len(sections)+1, 'text':text, 'page_number':page})
        return title, source, sections, 'pdf', missing_pages
    try:
        text = content.decode('utf-8').strip()
    except UnicodeDecodeError as error:
        raise ValueError('The Markdown file must use UTF-8 encoding.' if extension == '.md' else 'The text file must use UTF-8 encoding.') from error
    if '\x00' in text:
        raise ValueError('The document contains unsupported null characters.')
    if not text:
        raise ValueError('The document contains no text.')
    if extension == '.md':
        title = next((line[2:].strip() for line in text.splitlines() if line.startswith('# ') and line[2:].strip()), None)
        if not title:
            raise ValueError('The document needs a level-one title.')
        sections = split_markdown_sections({'filename':filename, 'title':title, 'content':text})
        if not sections:
            raise ValueError('The document has no non-empty ## sections.')
        return title, text, sections, 'markdown', None
    sections = [{'filename':filename, 'document_title':title, 'heading':'Text', 'section_order':1, 'text':text}]
    return title, text, sections, 'text', None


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
        return [{"filename": r["filename"], "size_bytes": r["size_bytes"], "status": r["status"], "file_type": r["file_type"], "created_at": r["created_at"].isoformat()} for r in rows]


def postgres_index_health(engine, workspace_id):
    with engine.connect() as con:
        _workspace(con, workspace_id)
        rows = con.execute(select(Document.filename, Document.status, func.count(DocumentChunk.id)).outerjoin(DocumentChunk, DocumentChunk.document_id == Document.id).where(Document.workspace_id == workspace_id).group_by(Document.id)).all()
    unavailable = sorted(r.filename for r in rows if r.status != 'ready' or r[2] == 0)
    return {"healthy": not unavailable, "document_count": len(rows), "chunk_count": sum(r[2] for r in rows), "documents_without_chunks": unavailable, "missing_documents": [], "duplicate_chunk_ids": [], "invalid_chunks": []}


def get_postgres_document(engine, workspace_id, filename):
    if not filename or '/' in filename or '\\' in filename or not filename.lower().endswith(('.md', '.txt', '.pdf')) or filename.lower() == 'readme.md':
        raise ValueError("Invalid document filename.")
    from types import SimpleNamespace
    with engine.connect() as con:
        _workspace(con, workspace_id)
        row = con.execute(select(Document).where(Document.workspace_id == workspace_id, Document.filename == filename)).mappings().first()
        if row is None:
            raise FileNotFoundError("Document not found.")
        doc = SimpleNamespace(**row)
        headings = con.execute(select(DocumentChunk.heading).where(DocumentChunk.document_id == doc.id).order_by(DocumentChunk.chunk_order)).scalars().all()
        return {"filename": doc.filename, "title": doc.title, "content": _source(doc), "chunk_count": len(headings), "indexed_headings": [heading or "" for heading in headings], "unextractable_pages": doc.unextractable_pages}


def upload_postgres_document(engine, workspace_id, filename, content, model):
    if not _valid_filename(filename):
        raise ValueError("Use a filename like 09_my_notes.md, notes.txt, or report.pdf.")
    if not content or len(content) > MAX_FILE_BYTES:
        raise ValueError("The file must be non-empty and no larger than 1 MB.")
    title, text, sections, file_type, missing_pages = _parse_document(filename, content)
    sections = tokenize_document_sections(sections, model)
    chunks = build_chunks(sections, version='token-v2')
    for chunk, section in zip(chunks, sections):
        chunk['page_number'] = section.get('page_number')
    vectors = embed_texts(model, [chunk['embedding_text'] for chunk in chunks])
    if len(vectors) != len(chunks) or any(len(v) != 384 or not any(v) or any(not math.isfinite(x) for x in v) for v in vectors):
        raise ValueError("Embedding vectors are invalid.")
    document_id = uuid.uuid4()
    try:
        with engine.begin() as con:
            _workspace(con, workspace_id)
            con.execute(Document.__table__.insert().values(id=document_id, workspace_id=workspace_id, filename=filename, title=title, file_type=file_type, storage_location='database', source_content=text, size_bytes=len(content), unextractable_pages=missing_pages, status='ready'))
            con.execute(DocumentChunk.__table__.insert(), [{"id": uuid.uuid4(), "document_id": document_id, "source_chunk_id": c['chunk_id'], "chunk_order": c['section_order'], "heading": c['heading'], "page_number": c['page_number'], "content": c['text'], "embedding_text": c['embedding_text'], "embedding": v, "embedding_model": EMBEDDING_MODEL, "chunking_version": c['chunking_version']} for c, v in zip(chunks, vectors)])
    except IntegrityError as error:
        if getattr(error.orig, 'sqlstate', None) == '23505':
            raise ValueError("A document with this filename already exists.") from error
        raise
    return {"filename": filename, "status": "ready", "chunks_added": len(chunks), "unextractable_pages": missing_pages}


def delete_postgres_document(engine, workspace_id, filename):
    if not _valid_filename(filename):
        raise ValueError("Invalid document filename.")
    with engine.begin() as con:
        _workspace(con, workspace_id)
        lock_graph_workspace(con, workspace_id)

        row = con.execute(select(Document.id).where(Document.workspace_id == workspace_id, Document.filename == filename).with_for_update()).first()
        if row is None:
            raise FileNotFoundError("Document not found.")
        count = con.execute(select(func.count()).select_from(DocumentChunk).where(DocumentChunk.document_id == row.id)).scalar_one()
        # Keep answers, but remove the deleted passage and mark its citation.
        messages = con.execute(
            select(ConversationMessage.id, ConversationMessage.sources)
            .join(Conversation, Conversation.id == ConversationMessage.conversation_id)
            .where(Conversation.workspace_id == workspace_id,
                   ConversationMessage.role == 'assistant',
                   ConversationMessage.sources.is_not(None))
            .with_for_update(of=ConversationMessage)
        ).all()
        for message in messages:
            changed = False
            retained = []
            for source in message.sources or []:
                if isinstance(source, dict) and (
                    source.get('document_id') == str(row.id) or
                    (not source.get('document_id') and source.get('filename') == filename)
                ):
                    retained.append({**source, 'text': '', 'deleted': True})
                    changed = True
                else:
                    retained.append(source)
            if changed:
                con.execute(update(ConversationMessage).where(ConversationMessage.id == message.id).values(sources=retained))
        con.execute(Document.__table__.delete().where(Document.id == row.id))
        cleanup_orphan_graph(con, workspace_id)
    # Legacy imported files are intentionally not deleted: JSON mode uses them.
    return {"filename": filename, "chunks_removed": count, "status": "deleted"}
