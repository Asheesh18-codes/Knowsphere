"""Store Markdown sources in PostgreSQL for transactional management.

Revision ID: b7c4d2e9f601
Revises: 3c474a497ecf
"""
from alembic import op
import sqlalchemy as sa

revision = "b7c4d2e9f601"
down_revision = "3c474a497ecf"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("documents", sa.Column("source_content", sa.Text(), nullable=True))


def downgrade():
    op.drop_column("documents", "source_content")
