"""Temporary browser-test server. Uses only the local test database and rolls back."""
import os
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path

import uvicorn
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from tests.tokenizer_stub import TestEmbeddingModel

import app.main as main
import app.auth as auth
import app.postgres_document_service as documents
import app.postgres_search_service as search
from app.models import User, Workspace

load_dotenv(Path(__file__).resolve().parent.parent / '.env')
url = make_url(os.environ['TEST_DATABASE_URL'])
if url.database != 'knowsphere_test' or url.host not in ('localhost', '127.0.0.1'):
    raise RuntimeError('Browser tests require the local knowsphere_test database.')
engine = create_engine(url)
connection = engine.connect()
transaction = connection.begin()
user_id, workspace_id = uuid.uuid4(), uuid.uuid4()
instance_id = uuid.uuid4()
test_email = f'browser-{user_id.hex}@example.com'
connection.execute(User.__table__.insert().values(id=user_id, email=test_email, password_hash=auth.hasher.hash('Browser test password 123!')))
connection.execute(Workspace.__table__.insert().values(id=workspace_id, owner_id=user_id, name='browser test'))
os.environ['KNOWSPHERE_ALLOWED_ORIGINS'] = 'http://localhost:3101,http://127.0.0.1:3101'

connection_lock = threading.RLock()

class TestEngine:
    @contextmanager
    def connect(self):
        with connection_lock:
            yield connection

    @contextmanager
    def begin(self):
        with connection_lock:
            with connection.begin_nested():
                yield connection

vector = [1.0] + [0.0] * 383
main.get_search_mode = lambda: 'postgres'
main.get_dev_workspace_id = lambda: workspace_id
main.get_database_engine = lambda: TestEngine()
live_provider = os.getenv('KNOWSPHERE_BROWSER_LIVE') == '1'
if not live_provider:
    main.classify_question = lambda client, question: 'AMBIGUOUS' if question == 'What should I do?' else 'CLEAR'
    main.assess_evidence = lambda client, question, results: 'INSUFFICIENT' if not results or 'population of Mars' in question else 'SUFFICIENT'
    def browser_rewrite(client, question, history):
        if question == 'Browser test forced failure':
            raise ValueError('Simulated rewrite failure')
        return question
    main.rewrite_followup = browser_rewrite
    main.generate_answer = lambda client, question, results: {
        'answer': 'The evidence is in the document [S1].',
        'sources': [{**result, 'label': f'S{i}'} for i, result in enumerate(results, 1)],
        'citation_warning': None,
    }
    documents.embed_texts = lambda model, texts: [vector for _ in texts]
    search.embed_texts = lambda model, texts: [vector for _ in texts]
    main.app.dependency_overrides[main.get_embedding_model] = lambda: TestEmbeddingModel()
    main.app.dependency_overrides[main.get_chunks] = lambda: []
    main.app.dependency_overrides[main.get_groq_client] = lambda: object()

verification_tokens = {}
auth.recovery_configuration = lambda: ('sender@example.com', 'test-secret', 'http://localhost:3101')
auth.send_verification_email = lambda email, token, config: verification_tokens.__setitem__(email, token)

@main.app.get('/__browser_test_verification', include_in_schema=False)
def browser_test_verification(email: str):
    return {'token': verification_tokens.get(email)}

supabase_stub = os.getenv('KNOWSPHERE_BROWSER_SUPABASE_STUB') == '1'
if supabase_stub:
    def verify_browser_supabase_token(token):
        if token != 'browser-test-supabase-access-token':
            raise main.HTTPException(status_code=401, detail='Invalid test token')
        return 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', test_email
    auth.verify_supabase_token = verify_browser_supabase_token

@main.app.get('/__browser_test_identity', include_in_schema=False)
def browser_test_identity():
    # Each isolated browser test starts with a fresh local auth throttle.
    with auth._attempt_lock:
        auth._attempts.clear()
    return {'kind': 'knowsphere-isolated-browser-test', 'instance_id': str(instance_id), 'workspace_id': str(workspace_id), 'email': test_email, 'provider': 'live' if live_provider else 'mock', 'supabase_stub': supabase_stub}

try:
    uvicorn.run(main.app, host='127.0.0.1', port=8001, log_level='warning')
finally:
    transaction.rollback()
    connection.close()
    engine.dispose()
