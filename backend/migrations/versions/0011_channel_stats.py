"""channel_stats: followers, reach and engagements of each social account, per period.

Revision ID: 0011_channel_stats
Revises: 0010_ingest_runs
"""
import sqlalchemy as sa
from alembic import op

revision = "0011_channel_stats"
down_revision = "0010_ingest_runs"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("channel_stats",
        sa.Column("network", sa.String(length=32), primary_key=True),
        sa.Column("days", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("ago", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("followers", sa.Integer(), nullable=True),
        sa.Column("new_followers", sa.Integer(), nullable=True),
        sa.Column("reach", sa.Integer(), nullable=True),
        sa.Column("engagements", sa.Integer(), nullable=True))


def downgrade():
    op.drop_table("channel_stats")
