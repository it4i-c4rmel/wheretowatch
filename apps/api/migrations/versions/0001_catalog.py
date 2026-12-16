"""Israeli catalog: sources, items and sync runs.

Revision ID: 0001_catalog
Revises:
Create Date: 2026-12-16
"""

import sqlalchemy as sa
from alembic import op

revision = "0001_catalog"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "catalog_sources",
        sa.Column("key", sa.String(40), primary_key=True),
        sa.Column("name_en", sa.String(100), nullable=False),
        sa.Column("name_he", sa.String(100), nullable=False),
        sa.Column("country", sa.String(2), nullable=False),
        sa.Column("website_url", sa.String(300), nullable=False),
        sa.Column("partial", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("last_sync_at", sa.DateTime(timezone=True)),
        sa.Column("last_sync_ok", sa.Boolean),
    )
    op.create_table(
        "catalog_items",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "source_key",
            sa.String(40),
            sa.ForeignKey("catalog_sources.key", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("external_id", sa.String(100), nullable=False),
        sa.Column("media_type", sa.String(10), nullable=False),
        sa.Column("offer_type", sa.String(10), nullable=False),
        sa.Column("title_he", sa.String(300)),
        sa.Column("title_en", sa.String(300)),
        sa.Column("year", sa.Integer),
        sa.Column("url", sa.String(500)),
        sa.Column("price_minor", sa.Integer),
        sa.Column("currency", sa.String(3)),
        sa.Column("extra", sa.JSON, nullable=False),
        sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("match_status", sa.String(10), nullable=False, server_default="pending"),
        sa.Column("tmdb_id", sa.Integer),
        sa.Column("match_score", sa.Float),
        sa.Column("matched_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("source_key", "external_id", name="uq_catalog_item_source_ref"),
    )
    op.create_index("ix_catalog_items_tmdb", "catalog_items", ["media_type", "tmdb_id"])
    op.create_index("ix_catalog_items_match_status", "catalog_items", ["match_status"])
    op.create_table(
        "sync_runs",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "source_key",
            sa.String(40),
            sa.ForeignKey("catalog_sources.key", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("ok", sa.Boolean),
        sa.Column("fetched", sa.Integer, nullable=False, server_default="0"),
        sa.Column("created", sa.Integer, nullable=False, server_default="0"),
        sa.Column("updated", sa.Integer, nullable=False, server_default="0"),
        sa.Column("deactivated", sa.Integer, nullable=False, server_default="0"),
        sa.Column("error", sa.Text),
    )


def downgrade() -> None:
    op.drop_table("sync_runs")
    op.drop_index("ix_catalog_items_match_status", table_name="catalog_items")
    op.drop_index("ix_catalog_items_tmdb", table_name="catalog_items")
    op.drop_table("catalog_items")
    op.drop_table("catalog_sources")
