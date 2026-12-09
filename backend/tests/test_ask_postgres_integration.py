import os, uuid
from contextlib import contextmanager
from pathlib import Path
import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
import app.main as main
import app.postgres_search_service as search_service
from app.models import User, Workspace, Document, DocumentChunk
from app.embedding_service import EMBEDDING_MODEL

@pytest.fixture
def client(monkeypatch):
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    url = make_url(os.environ['TEST_DATABASE_URL'])
    assert url.database == 'knowsphere_test' and url.host in ('127.0.0.1', 'localhost') and url.port == 5434
    engine = create_engine(url)
    with engine.connect() as con:
        tx = con.begin()
        owner, ws, ready, pending, other, other_ws = [uuid.uuid4() for _ in range(6)]
        con.execute(User.__table__.insert(), {'id': owner, 'email': f'{owner}@example.test'})
        con.execute(Workspace.__table__.insert(), [{'id': ws, 'owner_id': owner, 'name':'test'}, {'id':other_ws,'owner_id':owner,'name':'other'}])
        con.execute(Document.__table__.insert(), [dict(id=i, workspace_id=w, filename=n, title=n, file_type='markdown', storage_location='test', status=s) for i,w,n,s in [(ready,ws,'ready.md','ready'),(pending,ws,'pending.md','pending'),(other,other_ws,'outside.md','ready')]])
        v=[1.0]+[0.0]*383
        for doc, source in [(ready,'ready-source'),(other,'outside-source')]:
            con.execute(DocumentChunk.__table__.insert(), dict(id=uuid.uuid4(),document_id=doc,source_chunk_id=source,chunk_order=1,heading='Evidence',content='Evidence',embedding_text='Evidence',embedding=v,embedding_model=EMBEDDING_MODEL,chunking_version='test'))
        class Engine:
            @contextmanager
            def connect(self): yield con
            @contextmanager
            def begin(self):
                with con.begin_nested(): yield con
        monkeypatch.setattr(main,'get_search_mode',lambda:'postgres')
        monkeypatch.setattr(main,'get_dev_workspace_id',lambda:ws)
        monkeypatch.setattr(main,'get_database_engine',lambda:Engine())
        monkeypatch.setattr(main,'classify_question',lambda *args:'CLEAR')
        monkeypatch.setattr(main, 'assess_evidence', lambda client, question, results: 'SUFFICIENT' if results else 'INSUFFICIENT')
        monkeypatch.setattr(main,'generate_answer',lambda client,question,results: {'answer':'test','sources':results,'citation_warning':None})
        monkeypatch.setattr(search_service,'embed_texts',lambda model,texts:[v])
        main.app.dependency_overrides[main.get_embedding_model]=lambda:object()
        main.app.dependency_overrides[main.get_owned_workspace]=lambda:main.WorkspaceAccess(ws, owner)
        main.app.dependency_overrides[main.get_chunks]=lambda:[]
        main.app.dependency_overrides[main.get_groq_client]=lambda:object()
        try:
            with TestClient(main.app) as c: yield c
        finally:
            main.app.dependency_overrides.clear()
            tx.rollback()
    engine.dispose()

def test_real_postgres_search_and_workspace_filter(client):
    r=client.post('/ask',json={'question':'What is the evidence?'})
    assert r.status_code == 200
    assert [x['chunk_id'] for x in r.json()['sources']] == ['ready-source']
    r=client.post('/ask',json={'question':'What is the evidence?','document_filenames':['ready.md']})
    assert r.status_code == 200 and r.json()['sources'][0]['filename']=='ready.md'

@pytest.mark.parametrize('names,status', [(['missing.md'],404),(['outside.md'],404),(['pending.md'],409),(['ready.md','pending.md'],409)])
def test_rejects_invalid_scope(client,names,status):
    assert client.post('/ask',json={'question':'What is the evidence?','document_filenames':names}).status_code == status

