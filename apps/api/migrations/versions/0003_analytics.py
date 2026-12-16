"""Analytics: anonymous search, title-view, country-change and service-click events.

Revision ID: 0003_analytics
Revises: 0002_estimated_sources
Create Date: 2026-12-16
"""

import sqlalchemy as sa
from alembic import op

revision = "0003_analytics"
down_revision = "0002_estimated_sources"
branch_labels = None
depends_on = None


def _common() -> list[sa.Column]:
    return [
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("visitor_hash", sa.String(16)),
        sa.Column("ui_locale", sa.String(5), nullable=False),
        sa.Column("country_code", sa.String(2), nullable=False),
        sa.Column("device", sa.String(10), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "search_events",
        *_common(),
        sa.Column("query_norm", sa.String(100)),
        sa.Column("query_language", sa.String(5), nullable=False),
        sa.Column("result_count", sa.Integer, nullable=False),
        sa.Column("chosen_media_type", sa.String(10)),
        sa.Column("chosen_tmdb_id", sa.Integer),
    )
    op.create_index("ix_search_events_occurred", "search_events", ["occurred_at"])

    op.create_table(
        "title_views",
        *_common(),
        sa.Column("media_type", sa.String(10), nullable=False),
        sa.Column("tmdb_id", sa.Integer, nullable=False),
        sa.Column("available", sa.Boolean, nullable=False),
        sa.Column("offers_count", sa.Integer, nullable=False),
    )
    op.create_index("ix_title_views_occurred", "title_views", ["occurred_at"])
    op.create_index("ix_title_views_title", "title_views", ["media_type", "tmdb_id", "occurred_at"])

    op.create_table(
        "country_changes",
        *_common(),
        sa.Column("from_code", sa.String(2)),
        sa.Column("was_auto_detected", sa.Boolean, nullable=False),
    )
    op.create_index("ix_country_changes_occurred", "country_changes", ["occurred_at"])

    op.create_table(
        "service_clicks",
        *_common(),
        sa.Column("media_type", sa.String(10), nullable=False),
        sa.Column("tmdb_id", sa.Integer, nullable=False),
        sa.Column("offer_key", sa.String(60), nullable=False),
        sa.Column("offer_type", sa.String(10), nullable=False),
    )
    op.create_index("ix_service_clicks_occurred", "service_clicks", ["occurred_at"])
    op.create_index(
        "ix_service_clicks_title", "service_clicks", ["media_type", "tmdb_id", "occurred_at"]
    )


def downgrade() -> None:
    for table in ("service_clicks", "country_changes", "title_views", "search_events"):
        op.drop_table(table)
