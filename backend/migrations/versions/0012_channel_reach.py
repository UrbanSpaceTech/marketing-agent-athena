"""channel_reach: the people each social account reached, day by day.

Revision ID: 0012_channel_reach
Revises: 0011_channel_stats
"""
import sqlalchemy as sa
from alembic import op

revision = "0012_channel_reach"
down_revision = "0011_channel_stats"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("channel_reach",
        sa.Column("network", sa.String(length=32), primary_key=True),
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("reach", sa.Integer(), nullable=False))


def downgrade():
    op.drop_table("channel_reach")
