"""align schema additions with current models

Revision ID: 20260525_01
Revises: 20260507_03
Create Date: 2026-05-25
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "20260525_01"
down_revision = "20260507_03"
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
        if not _has_column("tm_user", "str_photo_url"):
            op.add_column("tm_user", sa.Column("str_photo_url", sa.String(length=512), nullable=True))
        if not _has_column("tm_user", "json_preferences"):
            op.add_column("tm_user", sa.Column("json_preferences", sa.JSON(), nullable=True))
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

    if "tr_transaction" in tables:
        if not _has_column("tr_transaction", "str_bucket"):
            op.add_column(
                "tr_transaction",
                sa.Column("str_bucket", sa.String(length=16), nullable=False, server_default="needs"),
            )
        if not _has_column("tr_transaction", "str_to_bucket"):
            op.add_column("tr_transaction", sa.Column("str_to_bucket", sa.String(length=16), nullable=True))

    if "tc_budget" in tables and not _has_column("tc_budget", "json_category_meta"):
        op.add_column("tc_budget", sa.Column("json_category_meta", sa.JSON(), nullable=True))

    if "tc_planned_payment" in tables:
        if not _has_column("tc_planned_payment", "str_bucket"):
            op.add_column(
                "tc_planned_payment",
                sa.Column("str_bucket", sa.String(length=16), nullable=False, server_default="needs"),
            )
        if not _has_column("tc_planned_payment", "str_category"):
            op.add_column(
                "tc_planned_payment",
                sa.Column("str_category", sa.String(length=128), nullable=False, server_default="Pagos"),
            )
        if not _has_column("tc_planned_payment", "json_custom_pay_dates"):
            op.add_column("tc_planned_payment", sa.Column("json_custom_pay_dates", sa.JSON(), nullable=True))
        if not _has_column("tc_planned_payment", "bln_auto_credit"):
            op.add_column(
                "tc_planned_payment",
                sa.Column("bln_auto_credit", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            )

    if "tc_salary_profile" in tables:
        if not _has_column("tc_salary_profile", "json_custom_pay_dates"):
            op.add_column("tc_salary_profile", sa.Column("json_custom_pay_dates", sa.JSON(), nullable=True))
        if not _has_column("tc_salary_profile", "str_last_pay_date"):
            op.add_column("tc_salary_profile", sa.Column("str_last_pay_date", sa.String(length=32), nullable=True))
        if not _has_column("tc_salary_profile", "bln_enabled"):
            op.add_column(
                "tc_salary_profile",
                sa.Column("bln_enabled", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            )
        if not _has_column("tc_salary_profile", "bln_auto_credit"):
            op.add_column(
                "tc_salary_profile",
                sa.Column("bln_auto_credit", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            )


def downgrade() -> None:
    # No downgrade destructivo en esta app productiva.
    pass
