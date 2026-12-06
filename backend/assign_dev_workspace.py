"""Review or assign an existing local development workspace to a local account."""
import argparse
import os
import uuid
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, func, select, update
from sqlalchemy.engine import make_url

from app.models import Document, User, Workspace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace-id', required=True, type=uuid.UUID)
    parser.add_argument('--email', required=True, help='Email of an already registered local account')
    parser.add_argument('--apply', action='store_true', help='Apply the ownership change after reviewing the dry run')
    args = parser.parse_args()
    load_dotenv(Path(__file__).resolve().parent / '.env')
    raw_url = os.environ.get('DATABASE_URL')
    if not raw_url:
        raise SystemExit('DATABASE_URL is not configured.')
    url = make_url(raw_url)
    if url.database != 'knowsphere_dev' or url.host not in ('localhost', '127.0.0.1'):
        raise SystemExit('This command only supports the local knowsphere_dev database.')
    if url.host == 'localhost':
        url = url.set(host='127.0.0.1')
    engine = create_engine(url, connect_args={'connect_timeout': 5})
    try:
        with engine.begin() as connection:
            workspace = connection.execute(select(Workspace.id, Workspace.owner_id, Workspace.name).where(Workspace.id == args.workspace_id).with_for_update()).first()
            target = connection.execute(select(User.id, User.email, User.password_hash).where(User.email == args.email.strip().lower())).first()
            if not workspace:
                raise SystemExit('Workspace not found.')
            if not target or not target.password_hash:
                raise SystemExit('Target must be an already registered local account.')
            count = connection.execute(select(func.count()).select_from(Document).where(Document.workspace_id == workspace.id)).scalar_one()
            print(f'Workspace: {workspace.name} ({workspace.id})')
            print(f'Current owner ID: {workspace.owner_id}')
            print(f'New owner: {target.email} ({target.id})')
            print(f'Documents retained: {count}')
            if args.apply:
                connection.execute(update(Workspace).where(Workspace.id == workspace.id).values(owner_id=target.id))
                print('Ownership updated.')
            else:
                print('Dry run only; no changes made. Add --apply after review.')
    finally:
        engine.dispose()


if __name__ == '__main__':
    main()
