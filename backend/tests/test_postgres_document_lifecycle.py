import os
import uuid
from contextlib import contextmanager
from pathlib import Path

import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url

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
        monkeypatch.setattr(main, 'generate_answer', lambda client, question, results: {'answer': 'Answer [S1]', 'sources': results, 'citation_warning': None})
        vector = [1.0] + [0.0] * 383
        monkeypatch.setattr(documents, 'embed_texts', lambda model, texts: [vector for _ in texts])
        monkeypatch.setattr(search, 'embed_texts', lambda model, texts: [vector])
        main.app.dependency_overrides[main.get_embedding_model] = lambda: object()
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
