"""review_totals: Google's own rating and review count. ai_summaries: the last saved summaries.

Revision ID: 0013_review_totals
Revises: 0012_channel_reach
"""
import sqlalchemy as sa
from alembic import op

revision = "0013_review_totals"
down_revision = "0012_channel_reach"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("review_totals",
        sa.Column("source", sa.String(length=32), primary_key=True),
        sa.Column("average_rating", sa.Float(), nullable=False),
        sa.Column("total_count", sa.Integer(), nullable=False))
    op.create_table("ai_summaries",
        sa.Column("key", sa.String(length=32), primary_key=True),
        sa.Column("content", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))


def downgrade():
    op.drop_table("ai_summaries")
    op.drop_table("review_totals")
