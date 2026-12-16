"""Analytics rollups: daily totals, per title and country, per search query.

Revision ID: 0004_analytics_rollups
Revises: 0003_analytics
Create Date: 2026-12-16
"""

import sqlalchemy as sa
from alembic import op

revision = "0004_analytics_rollups"
down_revision = "0003_analytics"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "analytics_daily",
        sa.Column("day", sa.Date, primary_key=True),
        sa.Column("visitors", sa.Integer, nullable=False),
        sa.Column("searches", sa.Integer, nullable=False),
        sa.Column("zero_result_searches", sa.Integer, nullable=False),
        sa.Column("title_views", sa.Integer, nullable=False),
        sa.Column("service_clicks", sa.Integer, nullable=False),
        sa.Column("country_changes", sa.Integer, nullable=False),
    )
    op.create_table(
        "title_daily",
        sa.Column("day", sa.Date, primary_key=True),
        sa.Column("media_type", sa.String(10), primary_key=True),
        sa.Column("tmdb_id", sa.Integer, primary_key=True),
        sa.Column("country_code", sa.String(2), primary_key=True),
        sa.Column("views", sa.Integer, nullable=False),
        sa.Column("clicks", sa.Integer, nullable=False),
        sa.Column("visitors", sa.Integer, nullable=False),
    )
    op.create_table(
        "search_daily",
        sa.Column("day", sa.Date, primary_key=True),
        sa.Column("query_norm", sa.String(100), primary_key=True),
        sa.Column("query_language", sa.String(5), primary_key=True),
        sa.Column("searches", sa.Integer, nullable=False),
        sa.Column("zero_results", sa.Integer, nullable=False),
    )


def downgrade() -> None:
    for table in ("search_daily", "title_daily", "analytics_daily"):
        op.drop_table(table)
