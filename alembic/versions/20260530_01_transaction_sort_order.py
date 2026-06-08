"""add manual sort order to transactions

Revision ID: 20260530_01
Revises: 20260529_01
Create Date: 2026-05-30
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20260530_01"
down_revision = "20260529_01"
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
    if not _has_column("tr_transaction", "int_sort_order"):
        op.add_column("tr_transaction", sa.Column("int_sort_order", sa.Integer(), nullable=True))


def downgrade() -> None:
    pass
