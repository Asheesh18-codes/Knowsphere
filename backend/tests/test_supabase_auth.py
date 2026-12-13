import uuid
from types import SimpleNamespace

import httpx
import pytest
from fastapi import HTTPException

import app.auth as auth
from tests.test_auth_workspace_isolation import environment, register, workspace


def test_provider_verification_uses_trusted_server_and_rejects_invalid(monkeypatch):
    monkeypatch.setenv('SUPABASE_URL', 'https://example.supabase.co')
    monkeypatch.setenv('SUPABASE_PUBLISHABLE_KEY', 'public-key')
    subject=str(uuid.uuid4())
    calls=[]
    def get(url, **kwargs):
        calls.append((url, kwargs))
        return SimpleNamespace(status_code=200, json=lambda:{'id':subject,'email':'person@example.com','email_confirmed_at':'2026-01-01T00:00:00Z'})
    monkeypatch.setattr(auth.httpx, 'get', get)
    assert auth.verify_supabase_token('valid-token') == (subject, 'person@example.com')
    assert calls[0][0]=='https://example.supabase.co/auth/v1/user'
    assert calls[0][1]['headers']['Authorization']=='Bearer valid-token'
    assert calls[0][1]['follow_redirects'] is False
    monkeypatch.setattr(auth.httpx, 'get', lambda *args, **kwargs:SimpleNamespace(status_code=401))
    with pytest.raises(HTTPException) as error: auth.verify_supabase_token('invalid')
    assert error.value.status_code==401


def test_provider_requires_verified_email_and_secure_configuration(monkeypatch):
    monkeypatch.setenv('SUPABASE_URL','https://example.supabase.co')
    monkeypatch.setenv('SUPABASE_PUBLISHABLE_KEY','public-key')
    monkeypatch.setattr(auth.httpx,'get',lambda *a,**k:SimpleNamespace(status_code=200,json=lambda:{'id':str(uuid.uuid4()),'email':'x@example.com'}))
    with pytest.raises(HTTPException) as error: auth.verify_supabase_token('token')
    assert error.value.status_code==401
    monkeypatch.setenv('SUPABASE_URL','http://example.supabase.co')
    with pytest.raises(HTTPException) as error: auth.verify_supabase_token('token')
    assert error.value.status_code==503


def test_local_workspace_preserved_only_after_explicit_google_link(environment):
    owner, other, connection, monkeypatch = environment
    email, csrf=register(owner)
    workspace_id=workspace(owner,csrf,'Existing private workspace')
    subject=str(uuid.uuid4())
    monkeypatch.setattr(auth,'verify_supabase_token',lambda token:(subject,email))
    other.headers['Origin']='http://localhost:3000'
    unlinked=other.post('/auth/supabase',json={'access_token':'valid'})
    assert unlinked.status_code==409
    assert other.get('/workspaces').status_code==401
    assert owner.post('/auth/supabase/link',json={'access_token':'valid'}).status_code==403
    linked=owner.post('/auth/supabase/link',headers={'X-CSRF-Token':csrf},json={'access_token':'valid'})
    assert linked.status_code==200
    signin=other.post('/auth/supabase',json={'access_token':'valid'})
    assert signin.status_code==200
    assert workspace_id in [item['id'] for item in other.get('/workspaces').json()['workspaces']]
    assert signin.json()['id']==owner.get('/auth/me').json()['id']


def test_google_identity_cannot_be_linked_to_another_user(environment):
    first, second, connection, monkeypatch=environment
    email1, csrf1=register(first)
    email2, csrf2=register(second)
    subject=str(uuid.uuid4())
    monkeypatch.setattr(auth,'verify_supabase_token',lambda token:(subject,email1))
    assert first.post('/auth/supabase/link',headers={'X-CSRF-Token':csrf1},json={'access_token':'valid'}).status_code==200
    assert second.post('/auth/supabase/link',headers={'X-CSRF-Token':csrf2},json={'access_token':'valid'}).status_code==409


def test_new_google_user_gets_a_distinct_account(environment):
    first, second, connection, monkeypatch=environment
    email, csrf=register(first)
    workspace_id=workspace(first,csrf,'Private')
    monkeypatch.setattr(auth,'verify_supabase_token',lambda token:(str(uuid.uuid4()),'new-google@example.com'))
    response=second.post('/auth/supabase',json={'access_token':'valid'})
    assert response.status_code==200
    assert second.get('/workspaces').json()['workspaces']==[]
    assert second.get('/documents',headers={'X-Workspace-ID':workspace_id}).status_code==404


def test_provider_endpoint_rejects_invalid_token_input(environment):
    first, second, connection, monkeypatch=environment
    monkeypatch.setattr(auth,'verify_supabase_token',lambda token: (_ for _ in ()).throw(AssertionError('invalid token must not be verified')))
    assert first.post('/auth/supabase',json={'access_token':'bad\nheader'}).status_code==422
    assert first.post('/auth/supabase',json={'access_token':'not-ascii-\u2603'}).status_code==422
