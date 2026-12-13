import os
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, update
from sqlalchemy.engine import make_url

import app.auth as auth
from tests.tokenizer_stub import TestEmbeddingModel

import app.main as main
import app.postgres_document_service as documents
import app.postgres_search_service as search
from app.models import AuthSession, User, Workspace

ORIGIN = 'http://localhost:3000'
PASSWORD = 'a long test password!'
_verification_tokens = {}


@pytest.fixture
def environment(monkeypatch):
    load_dotenv(Path(__file__).resolve().parent.parent / '.env')
    url = make_url(os.environ['TEST_DATABASE_URL'])
    assert url.database == 'knowsphere_test' and url.host in ('localhost', '127.0.0.1')
    engine = create_engine(url)
    with engine.connect() as con:
        transaction = con.begin()
        class TestEngine:
            @contextmanager
            def connect(self):
                yield con
            @contextmanager
            def begin(self):
                with con.begin_nested():
                    yield con
        test_engine = TestEngine()
        monkeypatch.setattr(main, 'get_database_engine', lambda: test_engine)
        monkeypatch.setattr(main, 'get_search_mode', lambda: 'postgres')
        vector = [1.0] + [0.0] * 383
        monkeypatch.setattr(documents, 'embed_texts', lambda model, texts: [vector for _ in texts])
        monkeypatch.setattr(search, 'embed_texts', lambda model, texts: [vector])
        monkeypatch.setattr(main, 'classify_question', lambda *args: 'CLEAR')
        monkeypatch.setattr(main, 'assess_evidence', lambda client, question, results: 'SUFFICIENT' if results else 'INSUFFICIENT')
        monkeypatch.setattr(main, 'generate_answer', lambda client, question, results: {'answer':'Evidence [S1]', 'sources':results, 'citation_warning':None})
        main.app.dependency_overrides[main.get_embedding_model] = lambda: TestEmbeddingModel()
        main.app.dependency_overrides[main.get_chunks] = lambda: []
        main.app.dependency_overrides[main.get_groq_client] = lambda: object()
        auth._attempts.clear()
        _verification_tokens.clear()
        monkeypatch.setattr(auth, 'recovery_configuration', lambda: ('sender@example.com', 'test-secret', 'http://localhost:3000'))
        monkeypatch.setattr(auth, 'send_verification_email', lambda email, token, config: _verification_tokens.__setitem__(email, token))
        try:
            with TestClient(main.app, headers={'Origin': ORIGIN}) as a, TestClient(main.app, headers={'Origin': ORIGIN}) as b:
                yield a, b, con, monkeypatch
        finally:
            main.app.dependency_overrides.clear()
            auth._attempts.clear()
            transaction.rollback()
    engine.dispose()


def register(client):
    email = f'{uuid.uuid4().hex}@example.com'
    response = client.post('/auth/register', json={'email':email})
    assert response.status_code == 202, response.text
    response = client.post('/auth/verify-registration', json={'token':_verification_tokens[email], 'password':PASSWORD})
    assert response.status_code == 201, response.text
    response = client.post('/auth/login', json={'email':email, 'password':PASSWORD})
    assert response.status_code == 200, response.text
    body = response.json()
    assert 'httponly' in response.headers['set-cookie'].lower()
    assert 'samesite=strict' in response.headers['set-cookie'].lower()
    return email, body['csrf_token']


def workspace(client, csrf, name):
    response = client.post('/workspaces', headers={'X-CSRF-Token':csrf}, json={'name':name})
    assert response.status_code == 201, response.text
    return response.json()['id']


def test_authentication_and_session_revocation(environment):
    a, _, con, _ = environment
    assert a.get('/auth/me').status_code == 401
    for method, path, kwargs in [('get','/documents',{}), ('get','/documents/01_test.md',{}), ('get','/index/health',{}), ('post','/ask',{'json':{'question':'What is this?'}}), ('post','/documents/upload',{'files':{'file':('01_test.md',b'# Test\n\n## Section\nText','text/markdown')}}), ('delete','/documents/01_test.md',{})]:
        assert getattr(a, method)(path, **kwargs).status_code == 401
    def model_must_not_load():
        raise AssertionError('Unauthenticated requests must not load the model')
    main.app.dependency_overrides[main.get_embedding_model] = model_must_not_load
    assert a.post('/ask', json={'question':'What is this?'}).status_code == 401
    main.app.dependency_overrides[main.get_embedding_model] = lambda: TestEmbeddingModel()
    email, csrf = register(a)
    assert a.get('/auth/me').json()['email'] == email
    assert a.post('/workspaces', json={'name':'No token'}).status_code == 403
    assert a.post('/workspaces', headers={'X-CSRF-Token':csrf, 'Origin':'http://evil.example'}, json={'name':'Bad origin'}).status_code == 403
    assert a.post('/auth/logout', headers={'X-CSRF-Token':csrf}).status_code == 200
    assert a.get('/auth/me').status_code == 401
    assert a.post('/auth/login', json={'email':email,'password':'incorrect password'}).status_code == 401
    login = a.post('/auth/login', json={'email':email,'password':PASSWORD})
    assert login.status_code == 200
    token = a.cookies.get(auth.COOKIE)
    import hashlib
    con.execute(update(AuthSession).where(AuthSession.token_hash == hashlib.sha256(token.encode()).hexdigest()).values(expires_at=datetime(2000, 1, 1, tzinfo=timezone.utc)))
    assert a.get('/auth/me').status_code == 401


def test_workspace_ownership_guards_all_document_paths(environment):
    a, b, _, monkeypatch = environment
    _, csrf_a = register(a)
    _, csrf_b = register(b)
    workspace_a, workspace_b = workspace(a, csrf_a, 'A'), workspace(b, csrf_b, 'B')
    assert [x['id'] for x in a.get('/workspaces').json()['workspaces']] == [workspace_a]
    assert [x['id'] for x in b.get('/workspaces').json()['workspaces']] == [workspace_b]
    headers_b = {'X-Workspace-ID':workspace_b, 'X-CSRF-Token':csrf_b}
    uploaded = b.post('/documents/upload', headers=headers_b, files={'file':('01_secret.md',b'# Private\n\n## Evidence\nPrivate evidence.','text/markdown')})
    assert uploaded.status_code == 201, uploaded.text
    headers_a = {'X-Workspace-ID':workspace_a, 'X-CSRF-Token':csrf_a}
    assert a.get('/documents', headers=headers_a).json()['documents'] == []
    assert a.get('/documents/01_secret.md', headers=headers_a).status_code == 404
    assert a.post('/ask', headers=headers_a, json={'question':'Private evidence?', 'document_filenames':['01_secret.md']}).status_code == 404
    assert a.delete('/documents/01_secret.md', headers=headers_a).status_code == 404
    uploaded_a = a.post('/documents/upload', headers=headers_a, files={'file':('01_alpha.md',b'# Own\n\n## Evidence\nOwn evidence.','text/markdown')})
    assert uploaded_a.status_code == 201, uploaded_a.text
    own_answer = a.post('/ask', headers=headers_a, json={'question':'What evidence is present?'})
    assert own_answer.status_code == 200
    assert {source['filename'] for source in own_answer.json()['sources']} == {'01_alpha.md'}
    forbidden = {'X-Workspace-ID':workspace_b, 'X-CSRF-Token':csrf_a}
    for method, path, kwargs in [('get','/documents',{}), ('get','/documents/01_secret.md',{}), ('get','/index/health',{}), ('post','/ask',{'json':{'question':'Private evidence?'}}), ('post','/documents/upload',{'files':{'file':('02_other.md',b'# A\n\n## X\nText','text/markdown')}}), ('delete','/documents/01_secret.md',{})]:
        assert getattr(a, method)(path, headers=forbidden, **kwargs).status_code == 404
    assert b.get('/documents/01_secret.md', headers=headers_b).status_code == 200
    answer = b.post('/ask', headers=headers_b, json={'question':'Private evidence?'})
    assert answer.status_code == 200 and answer.json()['sources'][0]['filename'] == '01_secret.md'
    monkeypatch.setattr(main, 'get_search_mode', lambda: 'json')
    assert b.get('/documents', headers=headers_b).status_code == 503


def test_transfer_during_ask_denies_retrieval(environment):
    a, b, connection, monkeypatch = environment
    _, csrf_a = register(a)
    email_b, _ = register(b)
    workspace_id = workspace(a, csrf_a, 'Original owner')
    headers = {'X-Workspace-ID': workspace_id, 'X-CSRF-Token': csrf_a}
    assert a.post('/documents/upload', headers=headers, files={'file': ('01_private.md', b'# Private\n\n## Evidence\nPrivate evidence.', 'text/markdown')}).status_code == 201
    new_owner = connection.execute(select(User.id).where(User.email == email_b)).scalar_one()
    def transfer(*args):
        connection.execute(update(Workspace).where(Workspace.id == uuid.UUID(workspace_id)).values(owner_id=new_owner))
        return 'CLEAR'
    monkeypatch.setattr(main, 'classify_question', transfer)
    result = a.post('/ask', headers=headers, json={'question': 'What is the evidence?'})
    assert result.status_code == 404
    assert 'sources' not in result.json()


def test_transfer_during_upload_denies_write(environment):
    a, b, connection, monkeypatch = environment
    _, csrf_a = register(a)
    email_b, _ = register(b)
    workspace_id = workspace(a, csrf_a, 'Original owner')
    new_owner = connection.execute(select(User.id).where(User.email == email_b)).scalar_one()
    def transfer(model, texts):
        connection.execute(update(Workspace).where(Workspace.id == uuid.UUID(workspace_id)).values(owner_id=new_owner))
        return [[1.0] + [0.0] * 383 for _ in texts]
    monkeypatch.setattr(documents, 'embed_texts', transfer)
    result = a.post('/documents/upload', headers={'X-Workspace-ID': workspace_id, 'X-CSRF-Token': csrf_a}, files={'file': ('01_private.md', b'# Private\n\n## Evidence\nPrivate evidence.', 'text/markdown')})
    assert result.status_code == 404
    assert connection.execute(select(Workspace.id).where(Workspace.id == uuid.UUID(workspace_id))).scalar_one()
    assert b.get('/documents', headers={'X-Workspace-ID': workspace_id}).json()['documents'] == []


@pytest.mark.parametrize('filename,content', [('private.txt', b'Private TXT evidence.'), ('private.pdf', None)])
def test_new_formats_remain_private(environment, filename, content):
    a, b, _, _ = environment
    _, csrf_a = register(a)
    _, csrf_b = register(b)
    workspace_a = workspace(a, csrf_a, 'A')
    workspace_b = workspace(b, csrf_b, 'B')
    if content is None:
        import pymupdf
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((72, 72), 'Private PDF evidence.')
        content = doc.tobytes()
        doc.close()
    owner_headers = {'X-Workspace-ID': workspace_a, 'X-CSRF-Token': csrf_a}
    assert a.post('/documents/upload', headers=owner_headers, files={'file': (filename, content, 'application/octet-stream')}).status_code == 201
    other_headers = {'X-Workspace-ID': workspace_b, 'X-CSRF-Token': csrf_b}
    assert b.get('/documents/' + filename, headers=other_headers).status_code == 404
    assert b.post('/ask', headers=other_headers, json={'question':'What is private?', 'document_filenames':[filename]}).status_code == 404
    assert b.delete('/documents/' + filename, headers=other_headers).status_code == 404
    assert b.get('/documents', headers=other_headers).json()['documents'] == []


def test_conversation_history_followup_and_workspace_isolation(environment):
    a, b, con, monkeypatch = environment
    _, csrf_a = register(a)
    _, csrf_b = register(b)
    wa = workspace(a, csrf_a, 'A')
    wb = workspace(b, csrf_b, 'B')
    ha = {'X-Workspace-ID':wa, 'X-CSRF-Token':csrf_a}
    hb = {'X-Workspace-ID':wb, 'X-CSRF-Token':csrf_b}
    assert a.post('/documents/upload',headers=ha,files={'file':('01_redis.md',b'# Redis\n\n## Limits\nRedis uses memory.','text/markdown')}).status_code == 201
    created = a.post('/conversations', headers=ha)
    assert created.status_code == 201
    cid = created.json()['id']
    assert b.get('/conversations/'+cid,headers=hb).status_code == 404
    assert b.post('/conversations/'+cid+'/ask',headers=hb,json={'question':'What is it?'}).status_code == 404
    assert b.get('/conversations',headers=hb).json()['conversations'] == []
    first = a.post('/conversations/'+cid+'/ask',headers=ha,json={'question':'Explain Redis'})
    assert first.status_code == 200, first.text
    captured = {}
    def rewrite(client, question, history):
        captured['history'] = history
        return 'What are the limitations of Redis?'
    monkeypatch.setattr(main, 'rewrite_followup', rewrite)
    searches=[]
    original=main.search_postgres_chunks
    def search_spy(**kwargs):
        searches.append(kwargs['query'])
        return original(**kwargs)
    monkeypatch.setattr(main, 'search_postgres_chunks', search_spy)
    second = a.post('/conversations/'+cid+'/ask',headers=ha,json={'question':'What are its limitations?'})
    assert second.status_code == 200, second.text
    assert searches == ['What are the limitations of Redis?']
    assert captured['history'][0]['content'] == 'Explain Redis'
    detail=a.get('/conversations/'+cid,headers=ha).json()
    assert [m['content'] for m in detail['messages'] if m['role']=='user'] == ['Explain Redis','What are its limitations?']
    assert detail['messages'][1]['sources'][0]['filename'] == '01_redis.md'
    assert a.get('/conversations',headers=ha).json()['conversations'][0]['title'] == 'Explain Redis'
    monkeypatch.setattr(main, 'rewrite_followup', lambda *args: (_ for _ in ()).throw(ValueError('failed')))
    assert a.post('/conversations/'+cid+'/ask',headers=ha,json={'question':'Try again'}).status_code == 502
    failed_detail = a.get('/conversations/'+cid,headers=ha).json()
    assert len(failed_detail['messages']) == 4
    assert failed_detail['draft_question'] == 'Try again'


@pytest.mark.parametrize('dependency', ['model', 'client'])
def test_draft_saved_before_service_initialization_failure(environment, dependency):
    from fastapi import HTTPException
    a, _, _, _ = environment
    _, csrf = register(a)
    ws = workspace(a, csrf, 'Drafts')
    headers = {'X-Workspace-ID':ws, 'X-CSRF-Token':csrf}
    cid = a.post('/conversations', headers=headers).json()['id']
    assert a.post('/documents/upload',headers=headers,files={'file':('01_notes.md',b'# Notes\n\n## Topic\nAvailable evidence.','text/markdown')}).status_code == 201
    target = main.get_embedding_model if dependency == 'model' else main.get_groq_client
    def unavailable():
        raise HTTPException(status_code=503, detail='Service unavailable')
    main.app.dependency_overrides[target] = unavailable
    response = a.post('/conversations/'+cid+'/ask', headers=headers, json={'question':'Please retain this question'})
    assert response.status_code == 503
    assert a.get('/conversations/'+cid, headers=headers).json()['draft_question'] == 'Please retain this question'


def test_delete_marks_answers_only_in_affected_workspace(environment):
    a, b, con, _ = environment
    _, ca = register(a); _, cb = register(b)
    wa = workspace(a, ca, 'A'); wb = workspace(b, cb, 'B')
    ha = {'X-Workspace-ID':wa, 'X-CSRF-Token':ca}; hb = {'X-Workspace-ID':wb, 'X-CSRF-Token':cb}
    for client, headers in [(a,ha),(b,hb)]:
        assert client.post('/documents/upload',headers=headers,files={'file':('01_private.md',b'# Secret\n\n## Data\nPrivate evidence.','text/markdown')}).status_code == 201
    aid = a.post('/conversations',headers=ha).json()['id']
    bid = b.post('/conversations',headers=hb).json()['id']
    assert a.post('/conversations/'+aid+'/ask',headers=ha,json={'question':'What is private?'}).status_code == 200
    assert b.post('/conversations/'+bid+'/ask',headers=hb,json={'question':'What is private?'}).status_code == 200
    assert a.delete('/documents/01_private.md',headers=ha).status_code == 200
    history_a = a.get('/conversations/'+aid,headers=ha).json()['messages']
    history_b = b.get('/conversations/'+bid,headers=hb).json()['messages']
    assert history_a[0]['content'] == 'What is private?'
    assert history_a[1]['content'] == 'Evidence [S1]'
    assert history_a[1]['sources'][0]['deleted'] is True
    assert history_a[1]['sources'][0]['text'] == ''
    assert history_b[1]['sources'][0]['text'].endswith('Private evidence.')
    message_id = history_a[1]['id']
    assert b.delete(f'/conversations/{aid}/answers/{message_id}',headers=hb).status_code == 404
    assert a.delete(f'/conversations/{aid}/answers/{message_id}',headers=ha).status_code == 200
    removed = a.get('/conversations/'+aid,headers=ha).json()['messages'][1]
    assert removed['content'] == 'This answer was removed.'
    assert removed['sources'] == []


def test_deleted_source_during_answer_is_not_persisted(environment, monkeypatch):
    a, _, _, _ = environment
    _, csrf = register(a); ws = workspace(a, csrf, 'A')
    headers = {'X-Workspace-ID':ws, 'X-CSRF-Token':csrf}
    assert a.post('/documents/upload',headers=headers,files={'file':('01_private.md',b'# Secret\n\n## Data\nPrivate evidence.','text/markdown')}).status_code == 201
    cid = a.post('/conversations',headers=headers).json()['id']
    def generate(client, question, results):
        documents.delete_postgres_document(main.get_database_engine(), uuid.UUID(ws), '01_private.md')
        return {'answer':'Private evidence.', 'sources':results, 'citation_warning':None}
    monkeypatch.setattr(main, 'generate_answer', generate)
    response = a.post('/conversations/'+cid+'/ask',headers=headers,json={'question':'What is private?'})
    assert response.status_code == 409, response.text
    detail = a.get('/conversations/'+cid,headers=headers).json()
    assert detail['messages'] == []
    assert detail['draft_question'] == 'What is private?'


def test_insufficient_evidence_status_is_persisted(environment, monkeypatch):
    a, _, _, _ = environment
    _, csrf = register(a); ws = workspace(a, csrf, 'Evidence')
    headers = {'X-Workspace-ID':ws, 'X-CSRF-Token':csrf}
    cid = a.post('/conversations',headers=headers).json()['id']
    empty = a.post('/conversations/'+cid+'/ask',headers=headers,json={'question':'What is the budget?'})
    assert empty.status_code == 200 and empty.json()['status'] == 'insufficient_evidence'
    assert empty.json()['sources'] == []
    assert a.post('/documents/upload',headers=headers,files={'file':('01_notes.md',b'# Notes\n\n## Subject\nThe server uses Redis.','text/markdown')}).status_code == 201
    monkeypatch.setattr(main, 'rewrite_followup', lambda client, question, history: question)
    monkeypatch.setattr(main, 'assess_evidence', lambda client, question, results:'INSUFFICIENT')
    monkeypatch.setattr(main, 'generate_answer', lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError('Must not generate answer')))
    absent = a.post('/conversations/'+cid+'/ask',headers=headers,json={'question':'What is the budget?'})
    assert absent.status_code == 200 and absent.json()['status'] == 'insufficient_evidence'
    assert absent.json()['sources'][0]['filename'] == '01_notes.md'
    detail = a.get('/conversations/'+cid,headers=headers).json()
    assert [m['status'] for m in detail['messages'] if m['role']=='assistant'] == ['insufficient_evidence', 'insufficient_evidence']


def test_empty_scope_does_not_load_model_or_groq(environment):
    from fastapi import HTTPException
    a, b, _, _ = environment
    _, csrf_a = register(a); _, csrf_b = register(b)
    wa = workspace(a, csrf_a, 'Empty'); wb = workspace(b, csrf_b, 'Private')
    ha = {'X-Workspace-ID':wa, 'X-CSRF-Token':csrf_a}; hb = {'X-Workspace-ID':wb, 'X-CSRF-Token':csrf_b}
    assert b.post('/documents/upload',headers=hb,files={'file':('01_secret.md',b'# Secret\n\n## Data\nPrivate evidence.','text/markdown')}).status_code == 201
    def unavailable():
        raise HTTPException(status_code=503, detail='Must not initialize')
    main.app.dependency_overrides[main.get_embedding_model] = unavailable
    main.app.dependency_overrides[main.get_groq_client] = unavailable
    direct = a.post('/ask',headers=ha,json={'question':'What is here?'})
    assert direct.status_code == 200 and direct.json()['status'] == 'insufficient_evidence'
    assert direct.json()['sources'] == []
    assert a.post('/ask',headers=ha,json={'question':'What is here?','document_filenames':['01_secret.md']}).status_code == 404
    cid = a.post('/conversations',headers=ha).json()['id']
    result = a.post('/conversations/'+cid+'/ask',headers=ha,json={'question':'What is here?'})
    assert result.status_code == 200 and result.json()['status'] == 'insufficient_evidence'
    detail = a.get('/conversations/'+cid,headers=ha).json()
    assert detail['messages'][-1]['status'] == 'insufficient_evidence'
    assert detail['draft_question'] is None
