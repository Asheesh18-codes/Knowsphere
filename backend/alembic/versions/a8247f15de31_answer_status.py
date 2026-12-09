"""Persist answer outcome for conversation history."""
from alembic import op
import sqlalchemy as sa
revision = 'a8247f15de31'
down_revision = 'f159c0a8d274'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('conversation_messages', sa.Column('answer_status', sa.String(32), nullable=True))


def downgrade():
    op.drop_column('conversation_messages', 'answer_status')
