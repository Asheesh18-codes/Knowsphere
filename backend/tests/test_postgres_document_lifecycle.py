import os
import uuid
from contextlib import contextmanager
from pathlib import Path

import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url

from tests.tokenizer_stub import TestEmbeddingModel

import app.main as main
import app.postgres_document_service as documents
import app.postgres_search_service as search
from app.models import User, Workspace, Document, DocumentChunk


@pytest.fixture
def client(monkeypatch):
    load_dotenv(Path(__file__).resolve().parent.parent / '.env')
    url = make_url(os.environ['TEST_DATABASE_URL'])
    assert url.database == 'knowsphere_test' and url.host in ('127.0.0.1', 'localhost') and url.port == 5434
    engine = create_engine(url)
    with engine.connect() as connection:
        transaction = connection.begin()
        user_id, workspace_id = uuid.uuid4(), uuid.uuid4()
        connection.execute(User.__table__.insert().values(id=user_id, email=f'{user_id}@example.test'))
        connection.execute(Workspace.__table__.insert().values(id=workspace_id, owner_id=user_id, name='lifecycle'))

        class TestEngine:
            @contextmanager
            def connect(self):
                yield connection

            @contextmanager
            def begin(self):
                with connection.begin_nested():
                    yield connection

        test_engine = TestEngine()
        monkeypatch.setattr(main, 'get_search_mode', lambda: 'postgres')
        monkeypatch.setattr(main, 'get_dev_workspace_id', lambda: workspace_id)
        monkeypatch.setattr(main, 'get_database_engine', lambda: test_engine)
        monkeypatch.setattr(main, 'classify_question', lambda *args: 'CLEAR')
        monkeypatch.setattr(main, 'assess_evidence', lambda client, question, results: 'SUFFICIENT' if results else 'INSUFFICIENT')
        monkeypatch.setattr(main, 'generate_answer', lambda client, question, results: {'answer': 'Answer [S1]', 'sources': results, 'citation_warning': None})
        vector = [1.0] + [0.0] * 383
        monkeypatch.setattr(documents, 'embed_texts', lambda model, texts: [vector for _ in texts])
        monkeypatch.setattr(search, 'embed_texts', lambda model, texts: [vector])
        main.app.dependency_overrides[main.get_embedding_model] = lambda: TestEmbeddingModel()
        main.app.dependency_overrides[main.get_owned_workspace] = lambda: main.WorkspaceAccess(workspace_id, user_id)
        main.app.dependency_overrides[main.get_chunks] = lambda: []
        main.app.dependency_overrides[main.get_groq_client] = lambda: object()
        try:
            with TestClient(main.app) as test_client:
                yield test_client, connection, workspace_id
        finally:
            main.app.dependency_overrides.clear()
            transaction.rollback()
    engine.dispose()


def test_upload_search_preview_delete_and_reupload(client):
    api, connection, workspace_id = client
    content = b'# Lifecycle\n\n## Signal\nUnique lifecycle evidence.'
    def upload():
        return api.post('/documents/upload', files={'file': ('99_lifecycle.md', content, 'text/markdown')})
    response = upload()
    assert response.status_code == 201, response.text
    assert response.json()['chunks_added'] == 1
    assert upload().status_code == 400
    response = api.get('/documents')
    assert [doc['filename'] for doc in response.json()['documents']] == ['99_lifecycle.md']
    response = api.get('/documents/99_lifecycle.md')
    assert response.status_code == 200, response.text
    assert response.json()['title'] == 'Lifecycle'
    assert 'Unique lifecycle evidence' in response.json()['content']
    response = api.post('/ask', json={'question': 'What is the signal?', 'document_filenames': ['99_lifecycle.md']})
    assert response.status_code == 200, response.text
    assert response.json()['sources'][0]['filename'] == '99_lifecycle.md'
    assert api.get('/index/health').json()['healthy'] is True
    assert api.delete('/documents/99_lifecycle.md').status_code == 200
    assert api.get('/documents/99_lifecycle.md').status_code == 404
    assert api.post('/ask', json={'question': 'What is the signal?', 'document_filenames': ['99_lifecycle.md']}).status_code == 404
    assert connection.execute(select(DocumentChunk.id).join(Document).where(Document.workspace_id == workspace_id)).all() == []
    assert upload().status_code == 201


def test_invalid_upload_is_not_stored(client):
    api, connection, workspace_id = client
    response = api.post('/documents/upload', files={'file': ('99_bad.md', b'# No sections', 'text/markdown')})
    assert response.status_code == 400
    assert connection.execute(select(Document.id).where(Document.workspace_id == workspace_id)).all() == []


def test_utf8_bom_before_only_title_is_rejected(client):
    api, connection, workspace_id = client
    content = b'\xef\xbb\xbf# Title\n\n## Section\nText'
    response = api.post('/documents/upload', files={'file': ('99_bom.md', content, 'text/markdown')})
    assert response.status_code == 400
    assert 'title' in response.json()['detail'].lower()
    assert connection.execute(select(Document.id).where(Document.workspace_id == workspace_id)).all() == []


def test_embedding_failure_does_not_write_document(client, monkeypatch):
    api, connection, workspace_id = client
    monkeypatch.setattr(documents, 'embed_texts', lambda model, texts: [[0.0] * 384 for _ in texts])
    response = api.post('/documents/upload', files={'file': ('99_bad.md', b'# Title\n\n## Section\nText', 'text/markdown')})
    assert response.status_code == 400
    assert connection.execute(select(Document.id).where(Document.workspace_id == workspace_id)).all() == []


def _pdf_bytes(pages):
    import pymupdf
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


@pytest.mark.parametrize('filename,content,mime', [
    ('notes.txt', b'First TXT signal.\nSecond TXT signal.', 'text/plain'),
    ('report.pdf', _pdf_bytes(['First page evidence.', 'Second page evidence.']), 'application/pdf'),
])
def test_new_document_types_lifecycle(client, filename, content, mime):
    api, connection, workspace_id = client
    def upload():
        return api.post('/documents/upload', files={'file': (filename, content, mime)})
    assert upload().status_code == 201
    assert upload().status_code == 400
    listed = api.get('/documents').json()['documents']
    assert filename in [doc['filename'] for doc in listed]
    listed_doc = next(doc for doc in listed if doc['filename'] == filename)
    assert listed_doc['size_bytes'] == len(content)
    assert listed_doc['file_type'] == ('pdf' if filename.endswith('.pdf') else 'text')
    from datetime import datetime
    assert datetime.fromisoformat(listed_doc['created_at']).tzinfo is not None
    preview = api.get('/documents/' + filename)
    assert preview.status_code == 200
    assert ('First page evidence.' if filename.endswith('.pdf') else 'First TXT signal.') in preview.json()['content']
    answer = api.post('/ask', json={'question': 'What evidence?', 'document_filenames': [filename]})
    assert answer.status_code == 200, answer.text
    sources = answer.json()['sources']
    assert all(source['filename'] == filename for source in sources)
    assert {source['page_number'] for source in sources} == ({1, 2} if filename.endswith('.pdf') else {None})
    assert api.delete('/documents/' + filename).status_code == 200
    assert api.get('/documents/' + filename).status_code == 404
    assert api.post('/ask', json={'question': 'What evidence?', 'document_filenames': [filename]}).status_code == 404
    assert connection.execute(select(DocumentChunk.id).join(Document).where(Document.workspace_id == workspace_id)).all() == []
    assert upload().status_code == 201


@pytest.mark.parametrize('filename,content', [
    ('broken.pdf', b'not a pdf'),
    ('scanned.pdf', _pdf_bytes(['', ''])),
    ('empty.txt', b'  '),
    ('invalid.txt', b'\xff'),
    ('null.txt', b'text\x00more'),
])
def test_invalid_new_types_do_not_write(client, filename, content):
    api, connection, workspace_id = client
    result = api.post('/documents/upload', files={'file': (filename, content, 'application/octet-stream')})
    assert result.status_code == 400, result.text
    assert connection.execute(select(Document.id).where(Document.workspace_id == workspace_id)).all() == []


def test_pdf_missing_text_pages_are_reported_and_persist(client):
    api, _, _ = client
    content = _pdf_bytes(['Readable page one.', '', 'Readable page three.'])
    result = api.post('/documents/upload', files={'file': ('mixed.pdf', content, 'application/pdf')})
    assert result.status_code == 201
    assert result.json()['unextractable_pages'] == [2]
    preview = api.get('/documents/mixed.pdf').json()
    assert preview['unextractable_pages'] == [2]
    assert '--- Page 2 ---\n[No extractable text on this page]' in preview['content']
    answer = api.post('/ask', json={'question': 'What is in the document?', 'document_filenames':['mixed.pdf']}).json()
    assert {s['page_number'] for s in answer['sources']} == {1, 3}


def test_existing_documents_have_unknown_file_size(client):
    api, connection, workspace_id = client
    connection.execute(Document.__table__.insert().values(id=uuid.uuid4(), workspace_id=workspace_id, filename='legacy.md', title='Legacy', file_type='markdown', storage_location='legacy', source_content='old text', status='ready'))
    assert api.get('/documents').json()['documents'][0]['size_bytes'] is None
