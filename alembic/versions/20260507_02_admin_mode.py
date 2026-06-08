"""admin mode schema updates

Revision ID: 20260507_02
Revises: 20260507_01
Create Date: 2026-05-07
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "20260507_02"
down_revision = "20260507_01"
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
    tables = set(inspector.get_table_names())

    if "tm_user" in tables:
        if not _has_column("tm_user", "str_role"):
            op.add_column("tm_user", sa.Column("str_role", sa.String(length=32), nullable=False, server_default="user"))
        if not _has_column("tm_user", "dt_ban_until"):
            op.add_column("tm_user", sa.Column("dt_ban_until", sa.DateTime(timezone=True), nullable=True))
        if not _has_column("tm_user", "bit_ban_permanent"):
            op.add_column(
                "tm_user",
                sa.Column("bit_ban_permanent", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            )
        if not _has_column("tm_user", "dt_last_login_at"):
            op.add_column("tm_user", sa.Column("dt_last_login_at", sa.DateTime(timezone=True), nullable=True))

    if "tc_sidebar_metric" not in tables:
        op.create_table(
            "tc_sidebar_metric",
            sa.Column("int_id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("str_path", sa.String(length=128), nullable=False),
            sa.Column("str_label", sa.String(length=128), nullable=False),
            sa.Column("int_visits", sa.Integer(), nullable=False, server_default="0"),
            sa.PrimaryKeyConstraint("int_id"),
        )
        op.create_index("ix_tc_sidebar_metric_str_path", "tc_sidebar_metric", ["str_path"], unique=True)


def downgrade() -> None:
    # No downgrade destructivo en esta app productiva.
    pass
