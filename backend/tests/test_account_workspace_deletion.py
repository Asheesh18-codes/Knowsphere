from sqlalchemy import func, select
from app.models import User, Workspace, Document, DocumentChunk, Conversation
from tests.test_auth_workspace_isolation import environment, register, workspace


def test_workspace_delete_is_scoped_and_removes_its_contents(environment):
    owner, other, con, _ = environment
    _, owner_csrf = register(owner)
    _, other_csrf = register(other)
    owned = workspace(owner, owner_csrf, 'Delete this')
    kept = workspace(owner, owner_csrf, 'Keep this')
    other_workspace = workspace(other, other_csrf, 'Other user')
    headers = {'X-CSRF-Token': owner_csrf, 'X-Workspace-ID': owned}
    upload = owner.post('/documents/upload', headers=headers, files={'file':('01_notes.md', b'# Notes\n\n## Text\nSome evidence.', 'text/markdown')})
    assert upload.status_code == 201, upload.text
    document_id = con.execute(select(Document.id).where(Document.workspace_id==owned)).scalar_one()
    assert owner.post('/conversations', headers=headers).status_code == 201
    assert other.delete(f'/workspaces/{owned}', headers={'X-CSRF-Token':other_csrf}).status_code == 404
    assert owner.delete(f'/workspaces/{owned}').status_code == 403
    assert owner.delete(f'/workspaces/{owned}', headers={'X-CSRF-Token':owner_csrf}).status_code == 200
    assert owner.delete(f'/workspaces/{owned}', headers={'X-CSRF-Token':owner_csrf}).status_code == 404
    ids = {str(row) for row in con.execute(select(Workspace.id)).scalars()}
    assert owned not in ids and kept in ids and other_workspace in ids
    assert con.execute(select(func.count()).select_from(Document).where(Document.workspace_id==owned)).scalar_one() == 0
    assert con.execute(select(func.count()).select_from(DocumentChunk).where(DocumentChunk.document_id==document_id)).scalar_one() == 0
    assert con.execute(select(func.count()).select_from(Conversation).where(Conversation.workspace_id==owned)).scalar_one() == 0


def test_account_deletion_revokes_sessions_and_keeps_other_users(environment):
    owner, other, con, _ = environment
    email, csrf = register(owner)
    other_email, other_csrf = register(other)
    owned = workspace(owner, csrf, 'Owner workspace')
    other_workspace = workspace(other, other_csrf, 'Other workspace')
    assert owner.delete('/auth/account').status_code == 403
    assert owner.delete('/auth/account', headers={'Origin':'http://evil.example', 'X-CSRF-Token':csrf}).status_code == 403
    assert owner.delete('/auth/account', headers={'X-CSRF-Token':csrf}).status_code == 200
    assert owner.get('/auth/me').status_code == 401
    assert con.execute(select(User.id).where(User.email==email)).first() is None
    assert con.execute(select(Workspace.id).where(Workspace.id==owned)).first() is None
    assert con.execute(select(User.id).where(User.email==other_email)).first() is not None
    assert con.execute(select(Workspace.id).where(Workspace.id==other_workspace)).first() is not None
    assert other.get('/auth/me').status_code == 200

