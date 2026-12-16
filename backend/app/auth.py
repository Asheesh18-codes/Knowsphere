"""Local account sessions and owner-scoped workspace dependencies."""
import hashlib
import hmac
import os
import secrets
import smtplib
import logging
from email.message import EmailMessage
import threading
import time
import uuid
from urllib.parse import urlsplit

import httpx
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field, TypeAdapter, field_validator
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.models import AuthSession, PasswordResetToken, PendingRegistration, User, Workspace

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


class SupabaseToken(BaseModel):
    access_token: str = Field(min_length=1, max_length=8192)

    @field_validator('access_token')
    @classmethod
    def validate_access_token(cls, value):
        if not value.isascii() or any(character.isspace() or ord(character) < 33 or ord(character) == 127 for character in value):
            raise ValueError('Invalid access token.')
        return value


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


def verify_supabase_token(access_token: str):
    """Verify with the configured Supabase Auth server, never by decoding alone."""
    base = os.getenv('SUPABASE_URL', '').rstrip('/')
    key = os.getenv('SUPABASE_PUBLISHABLE_KEY', '')
    parsed = urlsplit(base)
    if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password
            or parsed.path or parsed.query or parsed.fragment or not key):
        raise HTTPException(status_code=503, detail='Google sign-in is not configured.')
    try:
        response = httpx.get(f'{base}/auth/v1/user', headers={
            'apikey': key, 'Authorization': f'Bearer {access_token}',
        }, timeout=10.0, follow_redirects=False)
    except httpx.RequestError as error:
        raise HTTPException(status_code=503, detail='Authentication provider is unavailable.') from error
    if response.status_code in (401, 403):
        raise HTTPException(status_code=401, detail='Google session is invalid or expired.')
    if response.status_code != 200:
        raise HTTPException(status_code=503, detail='Authentication provider is unavailable.')
    try:
        body = response.json()
        subject = str(uuid.UUID(body['id']))
        email = str(TypeAdapter(EmailStr).validate_python(body['email'])).strip().lower()
        if not body.get('email_confirmed_at'):
            raise ValueError('Unverified email')
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise HTTPException(status_code=401, detail='Provider identity is incomplete.') from error
    return subject, email


@router.post('/auth/supabase')
def supabase_signin(data: SupabaseToken, request: Request, response: Response, engine=Depends(auth_engine)):
    check_origin(request)
    throttle_login(request)
    subject, email = verify_supabase_token(data.access_token)
    try:
        with engine.begin() as connection:
            user = connection.execute(select(User.id, User.email).where(User.auth_subject == subject)).first()
            if user is None:
                # An email match is not proof of ownership of a local account.
                existing = connection.execute(select(User.id).where(User.email == email)).first()
                if existing:
                    raise HTTPException(status_code=409, detail='This email already has a local account. Sign in with your local password and connect Google from the workspace screen.')
                user_id = uuid.uuid4()
                connection.execute(User.__table__.insert().values(id=user_id, email=email, auth_subject=subject))
                user_email = email
            else:
                user_id, user_email = user.id, user.email
            token, csrf = create_session(connection, user_id)
    except IntegrityError as error:
        raise HTTPException(status_code=409, detail='Account already exists. Sign in locally and connect Google.') from error
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail='Sign in is unavailable.') from error
    set_session_cookie(response, token)
    return {'id': str(user_id), 'email': user_email, 'csrf_token': csrf}


@router.post('/auth/supabase/link')
def link_supabase(data: SupabaseToken, request: Request, identity=Depends(require_csrf), engine=Depends(auth_engine)):
    subject, _ = verify_supabase_token(data.access_token)
    try:
        with engine.begin() as connection:
            row = connection.execute(select(User.id, User.auth_subject).where(User.id == identity['id']).with_for_update()).first()
            if row is None:
                raise HTTPException(status_code=401, detail='Sign in required.')
            if row.auth_subject is not None and row.auth_subject != subject:
                raise HTTPException(status_code=409, detail='This account is already connected to a different Google identity.')
            connection.execute(User.__table__.update().where(User.id == row.id).values(auth_subject=subject))
    except IntegrityError as error:
        raise HTTPException(status_code=409, detail='This Google identity is already connected to another account.') from error
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail='Account linking is unavailable.') from error
    return {'status':'linked'}


class RecoveryEmail(BaseModel):
    email: EmailStr


class ResetPassword(BaseModel):
    token: str = Field(min_length=32, max_length=128, pattern=r'^[A-Za-z0-9_-]+$')
    password: str = Field(min_length=12, max_length=128)


def recovery_configuration():
    sender = os.getenv('KNOWSPHERE_SMTP_USER', '').strip()
    password = os.getenv('KNOWSPHERE_SMTP_APP_PASSWORD', '')
    origin = os.getenv('KNOWSPHERE_RESET_ORIGIN', '').rstrip('/')
    if not sender or not password or origin not in (
        'http://localhost:3000',
        'http://127.0.0.1:3000',
        'http://localhost:3001',
        'http://127.0.0.1:3001',
    ):
        raise HTTPException(status_code=503, detail='Password recovery is not configured.')
    return sender, password, origin


def send_recovery_email(recipient, token, config):
    sender, password, origin = config
    message = EmailMessage()
    message['From'] = sender
    message['To'] = recipient
    message['Subject'] = 'Reset your KnowSphere password'
    message.set_content(f'Open this link within 30 minutes to reset your local KnowSphere password:\n\n{origin}/#reset={token}\n\nIf you did not request this, ignore this email.')
    with smtplib.SMTP_SSL('smtp.gmail.com', 465, timeout=10) as smtp:
        smtp.login(sender, password)
        smtp.send_message(message)


def issue_recovery(email, engine, config):
    # Run for every submitted address after returning the same generic response.
    try:
        with engine.begin() as connection:
            user = connection.execute(select(User.id).where(User.email == email, User.password_hash.is_not(None)).with_for_update()).first()
            if user is None:
                return
            token = secrets.token_urlsafe(32)
            connection.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id == user.id))
            connection.execute(PasswordResetToken.__table__.insert().values(token_hash=hashlib.sha256(token.encode('ascii')).hexdigest(), user_id=user.id, expires_at=datetime.now(timezone.utc) + timedelta(minutes=30)))
        send_recovery_email(email, token, config)
    except Exception:
        logging.getLogger(__name__).exception('Password recovery delivery failed')


@router.post('/auth/forgot-password')
def forgot_password(data: RecoveryEmail, request: Request, background_tasks: BackgroundTasks, engine=Depends(auth_engine)):
    check_origin(request)
    throttle_login(request)
    config = recovery_configuration()
    background_tasks.add_task(issue_recovery, str(data.email).strip().lower(), engine, config)
    return {'message': 'If a local account exists for that address, a reset email will be sent.'}


@router.post('/auth/reset-password')
def reset_password(data: ResetPassword, request: Request, engine=Depends(auth_engine)):
    check_origin(request)
    throttle_login(request)
    digest = hashlib.sha256(data.token.encode('ascii')).hexdigest()
    try:
        with engine.begin() as connection:
            # Lock the user first, consistent with token issuance, then consume the token.
            user_id = connection.execute(select(PasswordResetToken.user_id).where(PasswordResetToken.token_hash == digest, PasswordResetToken.expires_at > func.now())).scalar_one_or_none()
            if user_id is None:
                raise HTTPException(status_code=400, detail='This reset link is invalid or expired.')
            user = connection.execute(select(User.id).where(User.id == user_id).with_for_update()).scalar_one_or_none()
            consumed = connection.execute(delete(PasswordResetToken).where(PasswordResetToken.token_hash == digest, PasswordResetToken.expires_at > func.now()).returning(PasswordResetToken.user_id)).scalar_one_or_none()
            if user is None or consumed is None:
                raise HTTPException(status_code=400, detail='This reset link is invalid or expired.')
            connection.execute(User.__table__.update().where(User.id == user_id).values(password_hash=hasher.hash(data.password)))
            connection.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id == user_id))
            connection.execute(delete(AuthSession).where(AuthSession.user_id == user_id))
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail='Password reset is unavailable.') from error
    return {'status': 'password_reset'}


def send_verification_email(recipient, token, config):
    sender, password, origin = config
    message = EmailMessage()
    message['From'] = sender
    message['To'] = recipient
    message['Subject'] = 'Verify your KnowSphere email'
    message.set_content(f'Open this link within 30 minutes to complete your KnowSphere account:\n\n{origin}/#verify={token}\n\nIf you did not request this, ignore this email.')
    with smtplib.SMTP_SSL('smtp.gmail.com', 465, timeout=10) as smtp:
        smtp.login(sender, password)
        smtp.send_message(message)


def issue_registration(email, engine, config):
    try:
        with engine.begin() as connection:
            if connection.execute(select(User.id).where(User.email == email)).first():
                return
            token = secrets.token_urlsafe(32)
            from sqlalchemy.dialects.postgresql import insert
            statement = insert(PendingRegistration).values(email=email, token_hash=hashlib.sha256(token.encode('ascii')).hexdigest(), expires_at=datetime.now(timezone.utc) + timedelta(minutes=30))
            connection.execute(statement.on_conflict_do_update(index_elements=['email'], set_={'token_hash':statement.excluded.token_hash, 'expires_at':statement.excluded.expires_at}))
        send_verification_email(email, token, config)
    except Exception:
        logging.getLogger(__name__).exception('Verification email delivery failed')


@router.post('/auth/register', status_code=202)
def register(data: RecoveryEmail, request: Request, background_tasks: BackgroundTasks, engine=Depends(auth_engine)):
    check_origin(request)
    throttle_login(request)
    config = recovery_configuration()
    background_tasks.add_task(issue_registration, str(data.email).strip().lower(), engine, config)
    return {'message': 'If this address can be registered, a verification email will be sent.'}


@router.post('/auth/verify-registration', status_code=201)
def verify_registration(data: ResetPassword, request: Request, engine=Depends(auth_engine)):
    check_origin(request)
    throttle_login(request)
    digest = hashlib.sha256(data.token.encode('ascii')).hexdigest()
    try:
        with engine.begin() as connection:
            email = connection.execute(delete(PendingRegistration).where(PendingRegistration.token_hash == digest, PendingRegistration.expires_at > func.now()).returning(PendingRegistration.email)).scalar_one_or_none()
            if email is None:
                raise HTTPException(status_code=400, detail='This verification link is invalid or expired.')
            connection.execute(User.__table__.insert().values(id=uuid.uuid4(), email=email, password_hash=hasher.hash(data.password)))
    except IntegrityError as error:
        raise HTTPException(status_code=409, detail='This account could not be created. Please sign in or request a new link.') from error
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail='Account creation is unavailable.') from error
    return {'status': 'verified'}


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


@router.delete('/auth/account')
def delete_account(request: Request, response: Response, identity=Depends(require_csrf), engine=Depends(auth_engine)):
    try:
        with engine.begin() as connection:
            user = connection.execute(select(User.id, User.email).where(User.id == identity['id']).with_for_update()).first()
            if user is None:
                raise HTTPException(status_code=401, detail='Sign in required.')
            # Lock the account before removing workspaces so concurrent workspace creation cannot survive deletion.
            connection.execute(delete(Workspace).where(Workspace.owner_id == user.id))
            connection.execute(delete(PendingRegistration).where(PendingRegistration.email == user.email))
            connection.execute(delete(User).where(User.id == user.id))
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail='Account deletion is unavailable.') from error
    response.delete_cookie(COOKIE, path='/', httponly=True, samesite='strict', secure=os.getenv('KNOWSPHERE_COOKIE_SECURE', 'false').lower() == 'true')
    return {'status': 'deleted'}


@router.delete('/workspaces/{workspace_id}')
def delete_workspace(workspace_id: uuid.UUID, identity=Depends(require_csrf), engine=Depends(auth_engine)):
    try:
        with engine.begin() as connection:
            deleted = connection.execute(delete(Workspace).where(Workspace.id == workspace_id, Workspace.owner_id == identity['id']).returning(Workspace.id)).scalar_one_or_none()
            if deleted is None:
                raise HTTPException(status_code=404, detail='Workspace not found.')
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail='Workspace deletion is unavailable.') from error
    return {'status': 'deleted'}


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
