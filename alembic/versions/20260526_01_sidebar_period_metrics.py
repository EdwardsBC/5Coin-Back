"""store admin sidebar metrics by month and year

Revision ID: 20260526_01
Revises: 20260525_01
Create Date: 2026-05-26
"""
from __future__ import annotations

from datetime import UTC, datetime

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "20260526_01"
down_revision = "20260525_01"
branch_labels = None
depends_on = None


def _has_column(table: str, column: str) -> bool:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = {c["name"] for c in inspector.get_columns(table)}
    return column in cols


def _has_index(table: str, name: str) -> bool:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    return any(idx["name"] == name for idx in inspector.get_indexes(table))


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    now = datetime.now(UTC)

    if "tc_sidebar_metric" not in tables:
        op.create_table(
            "tc_sidebar_metric",
            sa.Column("int_id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("str_path", sa.String(length=128), nullable=False),
            sa.Column("str_label", sa.String(length=128), nullable=False),
            sa.Column("int_period_year", sa.Integer(), nullable=False),
            sa.Column("int_period_month", sa.Integer(), nullable=False),
            sa.Column("int_visits", sa.Integer(), nullable=False, server_default="0"),
            sa.PrimaryKeyConstraint("int_id"),
            sa.UniqueConstraint("str_path", "int_period_year", "int_period_month", name="uq_tc_sidebar_metric_path_period"),
        )
        op.create_index("ix_tc_sidebar_metric_str_path", "tc_sidebar_metric", ["str_path"], unique=False)
        op.create_index("ix_tc_sidebar_metric_int_period_year", "tc_sidebar_metric", ["int_period_year"], unique=False)
        op.create_index("ix_tc_sidebar_metric_int_period_month", "tc_sidebar_metric", ["int_period_month"], unique=False)
        return

    if not _has_column("tc_sidebar_metric", "int_period_year"):
        op.add_column("tc_sidebar_metric", sa.Column("int_period_year", sa.Integer(), nullable=True))
    if not _has_column("tc_sidebar_metric", "int_period_month"):
        op.add_column("tc_sidebar_metric", sa.Column("int_period_month", sa.Integer(), nullable=True))

    op.execute(
        sa.text(
            """
            UPDATE tc_sidebar_metric
            SET int_period_year = :year
            WHERE int_period_year IS NULL
            """
        ).bindparams(year=now.year)
    )
    op.execute(
        sa.text(
            """
            UPDATE tc_sidebar_metric
            SET int_period_month = :month
            WHERE int_period_month IS NULL
            """
        ).bindparams(month=now.month)
    )

    op.alter_column("tc_sidebar_metric", "int_period_year", existing_type=sa.Integer(), nullable=False)
    op.alter_column("tc_sidebar_metric", "int_period_month", existing_type=sa.Integer(), nullable=False)

    if _has_index("tc_sidebar_metric", "ix_tc_sidebar_metric_str_path"):
        op.drop_index("ix_tc_sidebar_metric_str_path", table_name="tc_sidebar_metric")
    op.create_index("ix_tc_sidebar_metric_str_path", "tc_sidebar_metric", ["str_path"], unique=False)

    if not _has_index("tc_sidebar_metric", "ix_tc_sidebar_metric_int_period_year"):
        op.create_index("ix_tc_sidebar_metric_int_period_year", "tc_sidebar_metric", ["int_period_year"], unique=False)
    if not _has_index("tc_sidebar_metric", "ix_tc_sidebar_metric_int_period_month"):
        op.create_index("ix_tc_sidebar_metric_int_period_month", "tc_sidebar_metric", ["int_period_month"], unique=False)
    if not _has_index("tc_sidebar_metric", "uq_tc_sidebar_metric_path_period"):
        op.create_index(
            "uq_tc_sidebar_metric_path_period",
            "tc_sidebar_metric",
            ["str_path", "int_period_year", "int_period_month"],
            unique=True,
        )


def downgrade() -> None:
    # No downgrade destructivo en esta app productiva.
    pass
