"""Catalog sources: estimated availability and TMDB provider id.

Revision ID: 0002_estimated_sources
Revises: 0001_catalog
Create Date: 2026-12-16
"""

import sqlalchemy as sa
from alembic import op

revision = "0002_estimated_sources"
down_revision = "0001_catalog"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "catalog_sources",
        sa.Column("estimated", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    op.add_column("catalog_sources", sa.Column("tmdb_provider_id", sa.Integer))


def downgrade() -> None:
    op.drop_column("catalog_sources", "tmdb_provider_id")
    op.drop_column("catalog_sources", "estimated")
