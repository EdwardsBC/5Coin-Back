"""backup history table

Revision ID: 20260507_03
Revises: 20260507_02
Create Date: 2026-05-07
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "20260507_03"
down_revision = "20260507_02"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    if "tc_backup_history" not in tables:
        op.create_table(
            "tc_backup_history",
            sa.Column("int_id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("str_action", sa.String(length=32), nullable=False),
            sa.Column("str_filename", sa.String(length=255), nullable=False),
            sa.Column("str_status", sa.String(length=16), nullable=False, server_default="success"),
            sa.Column("str_detail", sa.Text(), nullable=True),
            sa.Column("dt_created_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("int_id"),
        )
        op.create_index("ix_tc_backup_history_str_action", "tc_backup_history", ["str_action"], unique=False)


def downgrade() -> None:
    # Evitar downgrade destructivo.
    pass
