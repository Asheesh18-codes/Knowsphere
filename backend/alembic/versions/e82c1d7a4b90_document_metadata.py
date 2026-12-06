"""Store original upload size and pages without extractable PDF text."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY

revision = 'e82c1d7a4b90'
down_revision = 'd4e8f2a96301'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('documents', sa.Column('size_bytes', sa.Integer(), nullable=True))
    op.add_column('documents', sa.Column('unextractable_pages', ARRAY(sa.Integer()), nullable=True))


def downgrade():
    op.drop_column('documents', 'unextractable_pages')
    op.drop_column('documents', 'size_bytes')
