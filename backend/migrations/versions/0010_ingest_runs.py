"""ingest_runs: when each source last finished pulling, for the dashboard's "Updated" time.

Revision ID: 0010_ingest_runs
Revises: 0009_competitor_post_image
"""
import sqlalchemy as sa
from alembic import op

revision = "0010_ingest_runs"
down_revision = "0009_competitor_post_image"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("ingest_runs",
        sa.Column("source", sa.String(length=32), primary_key=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=False))


def downgrade():
    op.drop_table("ingest_runs")
