"""Temporary browser-test server. Uses only the local test database and rolls back."""
import os
import uuid
from contextlib import contextmanager
from pathlib import Path

import uvicorn
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

import app.main as main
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
connection.execute(User.__table__.insert().values(id=user_id, email=f'{user_id}@example.test'))
connection.execute(Workspace.__table__.insert().values(id=workspace_id, owner_id=user_id, name='browser test'))

class TestEngine:
    @contextmanager
    def connect(self):
        yield connection

    @contextmanager
    def begin(self):
        with connection.begin_nested():
            yield connection

vector = [1.0] + [0.0] * 383
main.get_search_mode = lambda: 'postgres'
main.get_dev_workspace_id = lambda: workspace_id
main.get_database_engine = lambda: TestEngine()
main.classify_question = lambda *args: 'CLEAR'
main.generate_answer = lambda client, question, results: {
    'answer': 'The evidence is in the document [S1].',
    'sources': [{**result, 'label': f'S{i}'} for i, result in enumerate(results, 1)],
    'citation_warning': None,
}
documents.embed_texts = lambda model, texts: [vector for _ in texts]
search.embed_texts = lambda model, texts: [vector for _ in texts]
main.app.dependency_overrides[main.get_embedding_model] = lambda: object()
main.app.dependency_overrides[main.get_chunks] = lambda: []
main.app.dependency_overrides[main.get_groq_client] = lambda: object()

@main.app.get('/__browser_test_identity', include_in_schema=False)
def browser_test_identity():
    return {'kind': 'knowsphere-isolated-browser-test', 'instance_id': str(instance_id), 'workspace_id': str(workspace_id)}

try:
    uvicorn.run(main.app, host='127.0.0.1', port=8001, log_level='warning')
finally:
    transaction.rollback()
    connection.close()
    engine.dispose()
