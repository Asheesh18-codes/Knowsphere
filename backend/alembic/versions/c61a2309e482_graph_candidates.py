"""Store graph extraction candidates for review.

Revision ID: c61a2309e482
Revises: be6b7239073f
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "c61a2309e482"
down_revision = "be6b7239073f"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "graph_candidates",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column(
            "workspace_id",
            sa.UUID(),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("document_id", sa.UUID(), nullable=False),
        sa.Column("chunk_id", sa.UUID(), nullable=False),
        sa.Column("source_digest", sa.String(64), nullable=False),
        sa.Column("candidate_digest", sa.String(64), nullable=False),
        sa.Column("relationship", JSONB(), nullable=False),
        sa.Column("extraction_version", sa.String(100), nullable=False),
        sa.Column("status", sa.String(16), server_default="pending", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["document_id", "workspace_id"],
            ["documents.id", "documents.workspace_id"],
            ondelete="CASCADE",
            name="fk_graph_candidates_document_workspace",
        ),
        sa.ForeignKeyConstraint(
            ["chunk_id", "document_id"],
            ["document_chunks.id", "document_chunks.document_id"],
            ondelete="CASCADE",
            name="fk_graph_candidates_chunk_document",
        ),
        sa.UniqueConstraint(
            "chunk_id", "source_digest", "candidate_digest",
            name="uq_graph_candidate_content",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')",
            name="ck_graph_candidate_status",
        ),
    )
    op.create_index("ix_graph_candidates_workspace_id", "graph_candidates", ["workspace_id"])


def downgrade():
    op.drop_index("ix_graph_candidates_workspace_id", table_name="graph_candidates")
    op.drop_table("graph_candidates")
