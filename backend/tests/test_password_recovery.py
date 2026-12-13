import hashlib
from datetime import datetime, timedelta, timezone
from sqlalchemy import select, update
import app.auth as auth
from app.models import PasswordResetToken
from tests.test_auth_workspace_isolation import environment, register, workspace, PASSWORD


def test_recovery_preserves_workspace_revokes_sessions_and_is_single_use(environment, monkeypatch):
    a, b, con, _ = environment
    email, csrf = register(a)
    workspace_id = workspace(a, csrf, 'Recovery workspace')
    assert b.post('/auth/login', json={'email':email, 'password':PASSWORD}).status_code == 200
    delivered = []
    monkeypatch.setattr(auth, 'recovery_configuration', lambda: ('sender', 'secret', 'http://localhost:3000'))
    monkeypatch.setattr(auth, 'send_recovery_email', lambda email, token, config: delivered.append((email, token)))
    unknown = a.post('/auth/forgot-password', json={'email':'unknown@example.com'})
    known = a.post('/auth/forgot-password', json={'email':email})
    assert unknown.status_code == known.status_code == 200
    assert unknown.json() == known.json()
    assert len(delivered) == 1
    token = delivered[0][1]
    assert con.execute(select(PasswordResetToken.token_hash)).scalar_one() == hashlib.sha256(token.encode()).hexdigest()
    new_password = 'a different good password!'
    assert b.post('/auth/reset-password', json={'token':token, 'password':new_password}).status_code == 200
    assert a.get('/auth/me').status_code == 401
    assert b.get('/auth/me').status_code == 401
    assert b.post('/auth/reset-password', json={'token':token, 'password':new_password}).status_code == 400
    assert b.post('/auth/login', json={'email':email,'password':PASSWORD}).status_code == 401
    assert b.post('/auth/login', json={'email':email,'password':new_password}).status_code == 200
    assert workspace_id in [item['id'] for item in b.get('/workspaces').json()['workspaces']]


def test_expired_token_and_bad_origin_are_rejected(environment, monkeypatch):
    a, _, con, _ = environment
    email, _ = register(a)
    delivered = []
    monkeypatch.setattr(auth, 'recovery_configuration', lambda: ('sender', 'secret', 'http://localhost:3000'))
    monkeypatch.setattr(auth, 'send_recovery_email', lambda email, token, config: delivered.append(token))
    assert a.post('/auth/forgot-password', headers={'Origin':'http://evil.example'}, json={'email':email}).status_code == 403
    assert a.post('/auth/forgot-password', json={'email':email}).status_code == 200
    con.execute(update(PasswordResetToken).values(expires_at=datetime.now(timezone.utc)-timedelta(seconds=1)))
    assert a.post('/auth/reset-password', json={'token':delivered[0], 'password':'another good password!'}).status_code == 400
