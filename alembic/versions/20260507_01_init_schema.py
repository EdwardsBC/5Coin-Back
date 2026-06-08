"""initial schema and additive column migrations

Revision ID: 20260507_01
Revises:
Create Date: 2026-05-07
"""
from __future__ import annotations

from alembic import op

from app import models as _models  # noqa: F401
from app.database import Base
from app.db_migrations import ensure_bucket_columns, ensure_tm_user_extra_columns

# revision identifiers, used by Alembic.
revision = "20260507_01"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=True)
    ensure_tm_user_extra_columns()
    ensure_bucket_columns()


def downgrade() -> None:
    # No downgrade destructivo para proteger datos productivos.
    pass
