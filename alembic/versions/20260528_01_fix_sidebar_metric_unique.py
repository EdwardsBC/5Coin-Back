"""drop obsolete unique index on sidebar metric path

Revision ID: 20260528_01
Revises: 20260526_01
Create Date: 2026-05-28
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20260528_01"
down_revision = "20260526_01"
branch_labels = None
depends_on = None


def _has_index(table: str, name: str) -> bool:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    return any(idx["name"] == name for idx in inspector.get_indexes(table))


def _index_is_unique(table: str, name: str) -> bool:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    for idx in inspector.get_indexes(table):
        if idx["name"] == name:
            return bool(idx.get("unique"))
    return False


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "tc_sidebar_metric" not in inspector.get_table_names():
        return

    if _index_is_unique("tc_sidebar_metric", "ix_tc_sidebar_metric_str_path"):
        op.drop_index("ix_tc_sidebar_metric_str_path", table_name="tc_sidebar_metric")
        op.create_index("ix_tc_sidebar_metric_str_path", "tc_sidebar_metric", ["str_path"], unique=False)

    col_names = {c["name"] for c in inspector.get_columns("tc_sidebar_metric")}
    if {"int_period_year", "int_period_month"}.issubset(col_names) and not _has_index(
        "tc_sidebar_metric", "uq_tc_sidebar_metric_path_period"
    ):
        op.create_index(
            "uq_tc_sidebar_metric_path_period",
            "tc_sidebar_metric",
            ["str_path", "int_period_year", "int_period_month"],
            unique=True,
        )


def downgrade() -> None:
    pass
