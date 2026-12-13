import uuid
from datetime import datetime, timedelta, timezone
from sqlalchemy import select, update
from app.models import User, PendingRegistration
from tests.test_auth_workspace_isolation import environment, _verification_tokens, PASSWORD, register


def test_registration_requires_email_verification(environment):
    client, _, con, _ = environment
    email = f'{uuid.uuid4().hex}@example.com'
    response = client.post('/auth/register', json={'email':email, 'password':'attacker supplied password'})
    assert response.status_code == 202
    assert client.get('/auth/me').status_code == 401
    assert con.execute(select(User.id).where(User.email == email)).first() is None
    token = _verification_tokens[email]
    assert client.post('/auth/login', json={'email':email,'password':'attacker supplied password'}).status_code == 401
    assert client.post('/auth/verify-registration', json={'token':token, 'password':PASSWORD}).status_code == 201
    assert client.get('/auth/me').status_code == 401
    assert client.post('/auth/verify-registration', json={'token':token, 'password':PASSWORD}).status_code == 400
    assert client.post('/auth/login', json={'email':email,'password':PASSWORD}).status_code == 200


def test_expired_and_replaced_links_fail_and_existing_account_is_preserved(environment):
    client, _, con, _ = environment
    email = f'{uuid.uuid4().hex}@example.com'
    assert client.post('/auth/register', json={'email':email}).status_code == 202
    old = _verification_tokens[email]
    assert client.post('/auth/register', json={'email':email}).status_code == 202
    new = _verification_tokens[email]
    assert client.post('/auth/verify-registration', json={'token':old, 'password':PASSWORD}).status_code == 400
    con.execute(update(PendingRegistration).where(PendingRegistration.email==email).values(expires_at=datetime.now(timezone.utc)-timedelta(seconds=1)))
    assert client.post('/auth/verify-registration', json={'token':new, 'password':PASSWORD}).status_code == 400
    assert con.execute(select(User.id).where(User.email == email)).first() is None


def test_duplicate_registration_does_not_modify_existing_account(environment):
    client, other, con, _ = environment
    email, _ = register(client)
    original = con.execute(select(User.id).where(User.email == email)).scalar_one()
    _verification_tokens.clear()
    assert other.post('/auth/register', json={'email':email}).status_code == 202
    assert email not in _verification_tokens
    assert con.execute(select(User.id).where(User.email == email)).scalar_one() == original
    assert other.get('/auth/me').status_code == 401
