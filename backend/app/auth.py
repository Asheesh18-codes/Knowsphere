"""Local account sessions and owner-scoped workspace dependencies."""
import hashlib
import hmac
import os
import secrets
import threading
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.models import AuthSession, User, Workspace

router = APIRouter()
COOKIE = 'knowsphere_session'
SESSION_SECONDS = 8 * 60 * 60
hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
_dummy_hash = hasher.hash('not-a-real-password-for-timing')
_attempts = {}
_attempt_lock = threading.Lock()


def auth_engine():
    # Late import avoids a module cycle and allows isolated test overrides.
    from app.main import get_database_engine
    return get_database_engine()


def check_origin(request: Request):
    configured = os.getenv('KNOWSPHERE_ALLOWED_ORIGINS', 'http://localhost:3000,http://127.0.0.1:3000')
    allowed = {origin.strip().rstrip('/') for origin in configured.split(',') if origin.strip()}
    if request.headers.get('origin', '').rstrip('/') not in allowed:
        raise HTTPException(status_code=403, detail='Request origin is not allowed.')


def throttle_login(request: Request):
    # A local single-process safeguard; production requires a shared rate limiter.
    key = request.client.host if request.client else 'unknown'
    now = time.monotonic()
    with _attempt_lock:
        for host, timestamps in list(_attempts.items()):
            live = [value for value in timestamps if now - value < 60]
            if live:
                _attempts[host] = live
            else:
                del _attempts[host]
        attempts = _attempts.setdefault(key, [])
        if len(attempts) >= 10:
            raise HTTPException(status_code=429, detail='Too many attempts. Try again later.')
        attempts.append(now)


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)


class WorkspaceInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)


def set_session_cookie(response: Response, token: str):
    secure = os.getenv('KNOWSPHERE_COOKIE_SECURE', 'false').lower() == 'true'
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True, secure=secure, samesite='strict', path='/')


def create_session(connection, user_id):
    token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    connection.execute(delete(AuthSession).where(AuthSession.user_id == user_id, AuthSession.expires_at <= func.now()))
    connection.execute(AuthSession.__table__.insert().values(
        token_hash=hashlib.sha256(token.encode('ascii')).hexdigest(), user_id=user_id,
        csrf_token=csrf, expires_at=datetime.now(timezone.utc) + timedelta(seconds=SESSION_SECONDS)))
    return token, csrf


def get_current_identity(request: Request, engine=Depends(auth_engine)):
    token = request.cookies.get(COOKIE, '')
    if not token or len(token) > 128 or not token.isascii():
        raise HTTPException(status_code=401, detail='Sign in required.')
    digest = hashlib.sha256(token.encode('ascii')).hexdigest()
    try:
        with engine.connect() as connection:
            row = connection.execute(select(User.id, User.email, AuthSession.csrf_token)
                .join(AuthSession, AuthSession.user_id == User.id)
                .where(AuthSession.token_hash == digest, AuthSession.expires_at > func.now())).first()
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail='Authentication is unavailable.') from error
    if row is None:
        raise HTTPException(status_code=401, detail='Sign in required.')
    return {'id': row.id, 'email': row.email, 'csrf_token': row.csrf_token}


def require_csrf(request: Request, identity=Depends(get_current_identity)):
    check_origin(request)
    token = request.headers.get('x-csrf-token', '')
    if not token or not token.isascii() or not hmac.compare_digest(token, identity['csrf_token']):
        raise HTTPException(status_code=403, detail='Invalid request token.')
    return identity


@dataclass(frozen=True)
class WorkspaceAccess:
    id: uuid.UUID
    owner_id: uuid.UUID


class OwnedWorkspaceEngine:
    """Hold a shared ownership lock for each protected database transaction."""
    def __init__(self, engine, access):
        self.engine = engine
        self.access = access

    @contextmanager
    def begin(self):
        with self.engine.begin() as connection:
            owned = connection.execute(
                select(Workspace.id).where(
                    Workspace.id == self.access.id,
                    Workspace.owner_id == self.access.owner_id,
                ).with_for_update(read=True)
            ).scalar_one_or_none()
            if owned is None:
                raise HTTPException(status_code=404, detail='Workspace not found.')
            yield connection

    connect = begin


def get_owned_workspace(request: Request, workspace_header: str | None = Header(None, alias='X-Workspace-ID'), identity=Depends(get_current_identity), engine=Depends(auth_engine)):
    # JSON storage has no user/workspace boundary, so fail closed.
    from app.main import get_search_mode
    if get_search_mode() != 'postgres':
        raise HTTPException(status_code=503, detail='Authenticated workspaces require PostgreSQL mode.')
    if request.method not in ('GET', 'HEAD', 'OPTIONS'):
        require_csrf(request, identity)
    try:
        workspace_id = uuid.UUID(workspace_header or '')
    except ValueError:
        raise HTTPException(status_code=400, detail='Select a workspace.')
    try:
        with engine.connect() as connection:
            owned = connection.execute(select(Workspace.id).where(Workspace.id == workspace_id, Workspace.owner_id == identity['id'])).scalar_one_or_none()
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail='Workspace is unavailable.') from error
    if owned is None:
        raise HTTPException(status_code=404, detail='Workspace not found.')
    return WorkspaceAccess(workspace_id, identity['id'])


@router.post('/auth/register', status_code=201)
def register(data: Credentials, request: Request, response: Response, engine=Depends(auth_engine)):
    check_origin(request)
    throttle_login(request)
    email = str(data.email).strip().lower()
    password_hash = hasher.hash(data.password)
    user_id = uuid.uuid4()
    try:
        with engine.begin() as connection:
            connection.execute(User.__table__.insert().values(id=user_id, email=email, password_hash=password_hash))
            token, csrf = create_session(connection, user_id)
    except IntegrityError as error:
        raise HTTPException(status_code=409, detail='An account with that email already exists.') from error
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail='Account creation is unavailable.') from error
    set_session_cookie(response, token)
    return {'id': str(user_id), 'email': email, 'csrf_token': csrf}


@router.post('/auth/login')
def login(data: Credentials, request: Request, response: Response, engine=Depends(auth_engine)):
    check_origin(request)
    throttle_login(request)
    email = str(data.email).strip().lower()
    try:
        with engine.begin() as connection:
            row = connection.execute(select(User.id, User.password_hash).where(User.email == email)).first()
            stored_hash = row.password_hash if row and row.password_hash else _dummy_hash
            try:
                valid = hasher.verify(stored_hash, data.password)
            except (VerificationError, InvalidHashError):
                valid = False
            if not valid or row is None or row.password_hash is None:
                raise HTTPException(status_code=401, detail='Invalid email or password.')
            token, csrf = create_session(connection, row.id)
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail='Sign in is unavailable.') from error
    set_session_cookie(response, token)
    return {'id': str(row.id), 'email': email, 'csrf_token': csrf}


@router.get('/auth/me')
def me(identity=Depends(get_current_identity)):
    return {**identity, 'id': str(identity['id'])}


@router.post('/auth/logout')
def logout(request: Request, response: Response, identity=Depends(require_csrf), engine=Depends(auth_engine)):
    token = request.cookies.get(COOKIE, '')
    try:
        with engine.begin() as connection:
            connection.execute(delete(AuthSession).where(AuthSession.token_hash == hashlib.sha256(token.encode('ascii')).hexdigest(), AuthSession.user_id == identity['id']))
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail='Sign out is unavailable.') from error
    response.delete_cookie(COOKIE, path='/', httponly=True, samesite='strict', secure=os.getenv('KNOWSPHERE_COOKIE_SECURE', 'false').lower() == 'true')
    return {'status': 'signed_out'}


@router.get('/workspaces')
def list_workspaces(identity=Depends(get_current_identity), engine=Depends(auth_engine)):
    try:
        with engine.connect() as connection:
            rows = connection.execute(select(Workspace.id, Workspace.name).where(Workspace.owner_id == identity['id']).order_by(Workspace.created_at, Workspace.id)).all()
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail='Workspaces are unavailable.') from error
    return {'workspaces': [{'id': str(row.id), 'name': row.name} for row in rows]}


@router.post('/workspaces', status_code=201)
def create_workspace(data: WorkspaceInput, identity=Depends(require_csrf), engine=Depends(auth_engine)):
    name = data.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail='Workspace name is required.')
    workspace_id = uuid.uuid4()
    try:
        with engine.begin() as connection:
            connection.execute(Workspace.__table__.insert().values(id=workspace_id, owner_id=identity['id'], name=name))
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail='Workspace creation is unavailable.') from error
    return {'id': str(workspace_id), 'name': name}
