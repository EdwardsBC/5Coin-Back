"""add created_at to transactions

Revision ID: 20260529_01
Revises: 20260528_01
Create Date: 2026-05-29
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20260529_01"
down_revision = "20260528_01"
branch_labels = None
depends_on = None


def _has_column(table: str, column: str) -> bool:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = {c["name"] for c in inspector.get_columns(table)}
    return column in cols


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "tr_transaction" not in inspector.get_table_names():
        return
    if not _has_column("tr_transaction", "dt_created_at"):
        op.add_column("tr_transaction", sa.Column("dt_created_at", sa.DateTime(timezone=True), nullable=True))
    op.execute(
        sa.text(
            """
            UPDATE tr_transaction
            SET dt_created_at = STR_TO_DATE(CONCAT(LEFT(str_date, 10), ' 12:00:00'), '%Y-%m-%d %H:%i:%s')
            WHERE dt_created_at IS NULL AND CHAR_LENGTH(str_date) >= 10
            """
        )
    )


def downgrade() -> None:
    pass
