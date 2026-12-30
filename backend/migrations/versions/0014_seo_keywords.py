"""seo_keywords: the searches the SEO tab tracks, edited on the page.

Revision ID: 0014_seo_keywords
Revises: 0013_review_totals
"""
import sqlalchemy as sa
from alembic import op

revision = "0014_seo_keywords"
down_revision = "0013_review_totals"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("seo_keywords",
        sa.Column("keyword", sa.String(length=100), primary_key=True))


def downgrade():
    op.drop_table("seo_keywords")
