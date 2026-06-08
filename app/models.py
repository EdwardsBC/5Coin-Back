from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, JSON, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class User(Base):
    """Usuarios (tabla maestra)."""

    __tablename__ = "tm_user"

    id: Mapped[int] = mapped_column("int_id", primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column("str_email", String(255), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column("str_hashed_password", String(255))
    name: Mapped[str] = mapped_column("str_name", String(255), default="Usuario")
    rule: Mapped[str] = mapped_column("str_rule", String(32), default="50/30/20")
    email_verified: Mapped[bool] = mapped_column("bit_email_verified", Boolean, default=True, nullable=False)
    verification_token: Mapped[Optional[str]] = mapped_column("str_verification_token", String(255), nullable=True)
    verification_token_expires: Mapped[Optional[datetime]] = mapped_column(
        "dt_verification_token_expires", DateTime(timezone=True), nullable=True
    )
    password_reset_token: Mapped[Optional[str]] = mapped_column("str_password_reset_token", String(255), nullable=True)
    password_reset_expires: Mapped[Optional[datetime]] = mapped_column(
        "dt_password_reset_expires", DateTime(timezone=True), nullable=True
    )
    photo_url: Mapped[Optional[str]] = mapped_column("str_photo_url", String(512), nullable=True)
    preferences: Mapped[Optional[dict]] = mapped_column("json_preferences", JSON, nullable=True)
    role: Mapped[str] = mapped_column("str_role", String(32), default="user")
    ban_until: Mapped[Optional[datetime]] = mapped_column("dt_ban_until", DateTime(timezone=True), nullable=True)
    ban_permanent: Mapped[bool] = mapped_column("bit_ban_permanent", Boolean, default=False, nullable=False)
    last_login_at: Mapped[Optional[datetime]] = mapped_column("dt_last_login_at", DateTime(timezone=True), nullable=True)

    transactions: Mapped[List["Transaction"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    goals: Mapped[List["Goal"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    budget: Mapped[Optional["Budget"]] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    planned_payments: Mapped[List["PlannedPayment"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    salary_profiles: Mapped[List["SalaryProfile"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class Transaction(Base):
    """Movimientos (transacciones)."""

    __tablename__ = "tr_transaction"

    id: Mapped[str] = mapped_column("str_id", String(36), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        "int_user_id", ForeignKey("tm_user.int_id", ondelete="CASCADE"), index=True
    )
    type: Mapped[str] = mapped_column("str_type", String(16))
    category: Mapped[str] = mapped_column("str_category", String(128))
    amount: Mapped[float] = mapped_column("dec_amount", Numeric(14, 2))
    date: Mapped[str] = mapped_column("str_date", String(32))
    description: Mapped[str] = mapped_column("str_description", Text())
    is_fixed: Mapped[bool] = mapped_column("bit_is_fixed", Boolean, default=False)
    is_ant: Mapped[bool] = mapped_column("bit_is_ant", Boolean, default=False)
    status: Mapped[str] = mapped_column("str_status", String(16), default="pending")
    bucket: Mapped[str] = mapped_column("str_bucket", String(16), default="needs")
    to_bucket: Mapped[Optional[str]] = mapped_column("str_to_bucket", String(16), nullable=True)
    created_at: Mapped[Optional[datetime]] = mapped_column("dt_created_at", DateTime(timezone=True), nullable=True)
    sort_order: Mapped[Optional[int]] = mapped_column("int_sort_order", nullable=True)

    user: Mapped[User] = relationship(back_populates="transactions")


class Goal(Base):
    """Metas de ahorro."""

    __tablename__ = "tr_goal"

    id: Mapped[str] = mapped_column("str_id", String(36), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        "int_user_id", ForeignKey("tm_user.int_id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column("str_title", String(255))
    target: Mapped[float] = mapped_column("dec_target", Numeric(14, 2))
    current: Mapped[float] = mapped_column("dec_current", Numeric(14, 2), default=0)
    deadline: Mapped[str] = mapped_column("str_deadline", String(32), default="")
    category: Mapped[str] = mapped_column("str_category", String(32), default="savings")

    user: Mapped[User] = relationship(back_populates="goals")


class Budget(Base):
    """Presupuesto y categorías (configuración)."""

    __tablename__ = "tc_budget"

    id: Mapped[int] = mapped_column("int_id", primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        "int_user_id",
        ForeignKey("tm_user.int_id", ondelete="CASCADE"),
        unique=True,
        index=True,
    )
    monthly_income: Mapped[float] = mapped_column("dec_monthly_income", Numeric(14, 2), default=0)
    categories: Mapped[dict] = mapped_column("json_categories", JSON, default=dict)
    category_meta: Mapped[dict] = mapped_column("json_category_meta", JSON, default=dict)

    user: Mapped[User] = relationship(back_populates="budget")


class PlannedPayment(Base):
    """Pagos recurrentes / recordatorios (planificador)."""

    __tablename__ = "tc_planned_payment"

    id: Mapped[str] = mapped_column("str_id", String(36), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        "int_user_id", ForeignKey("tm_user.int_id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column("str_title", String(255))
    description: Mapped[str] = mapped_column("str_description", Text(), default="")
    amount: Mapped[float] = mapped_column("dec_amount", Numeric(14, 2))
    cycle: Mapped[str] = mapped_column("str_cycle", String(32))
    weekly_days: Mapped[Optional[list]] = mapped_column("json_weekly_days", JSON, nullable=True)
    day_of_month: Mapped[Optional[int]] = mapped_column("int_day_of_month", nullable=True)
    month_of_year: Mapped[Optional[int]] = mapped_column("int_month_of_year", nullable=True)
    due_date: Mapped[str] = mapped_column("str_due_date", String(32))
    status: Mapped[str] = mapped_column("str_status", String(16), default="pending")
    enabled: Mapped[bool] = mapped_column("bit_enabled", Boolean, default=True)
    late_fee: Mapped[float] = mapped_column("dec_late_fee", Numeric(14, 2), default=0)
    late_fee_interval: Mapped[str] = mapped_column("str_late_fee_interval", String(16), default="once")
    category: Mapped[str] = mapped_column("str_category", String(128), default="Pagos")
    bucket: Mapped[str] = mapped_column("str_bucket", String(16), default="needs")
    custom_pay_dates: Mapped[Optional[dict]] = mapped_column("json_custom_pay_dates", JSON, nullable=True)
    auto_credit: Mapped[bool] = mapped_column("bln_auto_credit", default=False)

    user: Mapped[User] = relationship(back_populates="planned_payments")


class SalaryProfile(Base):
    """Perfiles de sueldo (planificador)."""

    __tablename__ = "tc_salary_profile"

    id: Mapped[str] = mapped_column("str_id", String(36), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        "int_user_id", ForeignKey("tm_user.int_id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column("str_name", String(255))
    gross_amount: Mapped[float] = mapped_column("dec_gross_amount", Numeric(14, 2))
    net_amount: Mapped[float] = mapped_column("dec_net_amount", Numeric(14, 2))
    pay_cycle: Mapped[str] = mapped_column("str_pay_cycle", String(32))
    pay_day: Mapped[Optional[int]] = mapped_column("int_pay_day", nullable=True)
    custom_pay_dates: Mapped[Optional[dict]] = mapped_column("json_custom_pay_dates", JSON, nullable=True)
    last_pay_date: Mapped[Optional[str]] = mapped_column("str_last_pay_date", String(32), nullable=True)
    enabled: Mapped[bool] = mapped_column("bln_enabled", default=True)
    auto_credit: Mapped[bool] = mapped_column("bln_auto_credit", default=False)

    user: Mapped[User] = relationship(back_populates="salary_profiles")


class SidebarMetric(Base):
    """Métricas globales de uso de paneles del sidebar."""

    __tablename__ = "tc_sidebar_metric"
    __table_args__ = (
        UniqueConstraint("str_path", "int_period_year", "int_period_month", name="uq_tc_sidebar_metric_path_period"),
    )

    id: Mapped[int] = mapped_column("int_id", primary_key=True, autoincrement=True)
    path: Mapped[str] = mapped_column("str_path", String(128), index=True)
    label: Mapped[str] = mapped_column("str_label", String(128))
    period_year: Mapped[int] = mapped_column("int_period_year", index=True)
    period_month: Mapped[int] = mapped_column("int_period_month", index=True)
    visits: Mapped[int] = mapped_column("int_visits", default=0)


class BackupHistory(Base):
    """Histórico de exportaciones/importaciones de backups Excel."""

    __tablename__ = "tc_backup_history"

    id: Mapped[int] = mapped_column("int_id", primary_key=True, autoincrement=True)
    action: Mapped[str] = mapped_column("str_action", String(32), index=True)  # export | import
    filename: Mapped[str] = mapped_column("str_filename", String(255))
    status: Mapped[str] = mapped_column("str_status", String(16), default="success")  # success | failed
    detail: Mapped[Optional[str]] = mapped_column("str_detail", Text(), nullable=True)
    created_at: Mapped[datetime] = mapped_column("dt_created_at", DateTime(timezone=True))
