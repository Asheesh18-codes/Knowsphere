"""Add single-use password recovery tokens."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
revision = 'c8d34b6e2a10'
down_revision = 'a8247f15de31'
branch_labels = None
depends_on = None

def upgrade():
    op.create_table('password_reset_tokens', sa.Column('token_hash', sa.String(64), primary_key=True), sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False), sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False))
    op.create_index('ix_password_reset_tokens_user_id', 'password_reset_tokens', ['user_id'])

def downgrade():
    op.drop_index('ix_password_reset_tokens_user_id', table_name='password_reset_tokens')
    op.drop_table('password_reset_tokens')
