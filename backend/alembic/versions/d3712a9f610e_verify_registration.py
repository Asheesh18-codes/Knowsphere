"""Require email verification for new local accounts."""
from alembic import op
import sqlalchemy as sa
revision = 'd3712a9f610e'
down_revision = 'c8d34b6e2a10'
branch_labels = None
depends_on = None

def upgrade():
    op.create_table('pending_registrations', sa.Column('email', sa.Text(), primary_key=True), sa.Column('token_hash', sa.String(64), nullable=False, unique=True), sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False))

def downgrade():
    op.drop_table('pending_registrations')
