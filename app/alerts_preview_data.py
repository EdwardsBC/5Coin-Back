"""Contexto dinámico para el correo de prueba de alertas (pagos, nómina, presupuesto, hormiga)."""

from __future__ import annotations

import calendar as cal_module
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app import schemas
from app.models import Budget, PlannedPayment, SalaryProfile, Transaction, User
from app.services import current_calendar_month_prefix, mark_overdue_planned_payments, sync_budget_monthly_income_from_transactions

_CYCLE_ES: dict[str, str] = {
    "daily": "Diario",
    "weekly": "Semanal",
    "biweekly": "Quincenal",
    "monthly": "Mensual",
    "yearly": "Anual",
    "last_day": "Último día del mes",
    "custom": "Personalizado",
}


def _parse_iso_day(s: str | None) -> date | None:
    if not s or not isinstance(s, str):
        return None
    raw = (s.strip() or "")[:10]
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


def _clamp_dom(y: int, m: int, day: int) -> date:
    last = cal_module.monthrange(y, m)[1]
    return date(y, m, min(max(1, day), last))


def _estimate_next_pay_date_salary(row: SalaryProfile, today: date) -> tuple[date | None, str]:
    """Aproxima la siguiente fecha de pago (mensual último día, custom, día fijo + semanal/bisemanal desde last_pay)."""
    pay_cycle = (row.pay_cycle or "monthly").strip()
    cd = row.custom_pay_dates if isinstance(row.custom_pay_dates, dict) else {}
    lp = _parse_iso_day(row.last_pay_date)

    if pay_cycle == "custom" and cd:
        jm0 = today.month - 1  # año-mes igual que índices JS (enero = 0)
        for add in range(13):
            eff = jm0 + add
            chk_y = today.year + eff // 12
            chk_m = eff % 12 + 1
            key = f"{chk_y}-{str(chk_m).zfill(2)}"
            day_raw = cd.get(key)
            if day_raw is None:
                continue
            try:
                dnum = int(day_raw)
            except (TypeError, ValueError):
                continue
            pay_d = _clamp_dom(chk_y, chk_m, dnum)
            if pay_d >= today:
                return pay_d, pay_cycle

    if pay_cycle == "last_day":
        last_dom = date(today.year, today.month, cal_module.monthrange(today.year, today.month)[1])
        if last_dom < today:
            ny = today.year + (1 if today.month == 12 else 0)
            nm = today.month % 12 + 1
            pay_d = date(ny, nm, cal_module.monthrange(ny, nm)[1])
            return pay_d, pay_cycle
        return last_dom, pay_cycle

    if row.pay_day is not None:
        pd = row.pay_day
        pay_d = _clamp_dom(today.year, today.month, pd)
        if pay_d < today:
            ny = today.year + (1 if today.month == 12 else 0)
            nm = today.month % 12 + 1
            pay_d = _clamp_dom(ny, nm, pd)
        return pay_d, pay_cycle

    step_days = {"weekly": 7, "biweekly": 14}.get(pay_cycle)
    if step_days is not None and lp is not None:
        cand = lp
        while cand < today:
            cand += timedelta(days=step_days)
        return cand, pay_cycle

    if pay_cycle == "daily":
        return today, pay_cycle

    return None, pay_cycle


@dataclass(frozen=True)
class AlertsPreviewPaymentRow:
    title: str
    amount: float
    due_date: str
    days_until_due: int | None
    status_label: str


@dataclass(frozen=True)
class AlertsPreviewSalaryRow:
    name: str
    net_amount: float
    next_date_iso: str | None
    days_until_pay: int | None
    cycle_label: str


@dataclass(frozen=True)
class AlertsPreviewBudget:
    monthly_income_ref: float
    month_expenses_total: float
    utilization_pct: float | None
    threshold_pct: int
    points_to_threshold_pct: float | None


@dataclass(frozen=True)
class AlertsPreviewAnt:
    count_month: int
    total_month: float
    recent: list[tuple[str, float]]


@dataclass(frozen=True)
class AlertsPreviewSnapshot:
    payments: list[AlertsPreviewPaymentRow]
    salaries: list[AlertsPreviewSalaryRow]
    budget: AlertsPreviewBudget
    ant: AlertsPreviewAnt


def _payment_status_es(st: str) -> str:
    if st == "paid":
        return "Pagado"
    if st == "overdue":
        return "Atrasado"
    return "Pendiente"


def format_currency_es_plain(n: float) -> str:
    return f"{n:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def build_alerts_preview_snapshot(db: Session, user: User, prefs: schemas.UserAlertsTestBody) -> AlertsPreviewSnapshot:
    mark_overdue_planned_payments(db, user.id)
    today = date.today()
    month_prefix = current_calendar_month_prefix()

    txs = (
        db.query(Transaction).filter(Transaction.user_id == user.id).order_by(Transaction.date.desc()).all()
    )

    budget_row = db.query(Budget).filter(Budget.user_id == user.id).first()
    monthly_income_ref = 0.0
    if budget_row:
        sync_budget_monthly_income_from_transactions(db, budget_row, txs)
        db.refresh(budget_row)
        monthly_income_ref = float(budget_row.monthly_income or 0)

    payments: list[AlertsPreviewPaymentRow] = []
    for p in (
        db.query(PlannedPayment)
        .filter(PlannedPayment.user_id == user.id)
        .order_by(PlannedPayment.due_date.asc())
        .all()
    ):
        if not p.enabled:
            continue
        due = _parse_iso_day(p.due_date)
        due_s = p.due_date[:10] if p.due_date else ""
        amt = float(p.amount or 0)
        st_vis = getattr(p, "status", "") or "pending"
        title = str(p.title or "Pago")

        delta = None
        if due is not None:
            delta = (due - today).days

        payments.append(
            AlertsPreviewPaymentRow(
                title=title,
                amount=amt,
                due_date=due_s,
                days_until_due=delta,
                status_label=_payment_status_es(st_vis),
            ),
        )

    salaries: list[AlertsPreviewSalaryRow] = []
    for s in db.query(SalaryProfile).filter(SalaryProfile.user_id == user.id).all():
        next_d, cyc = _estimate_next_pay_date_salary(s, today)
        next_iso = next_d.isoformat() if next_d else None
        days_pay = (next_d - today).days if next_d else None
        salaries.append(
            AlertsPreviewSalaryRow(
                name=str(s.name or "Sueldo"),
                net_amount=float(s.net_amount or 0),
                next_date_iso=next_iso,
                days_until_pay=days_pay,
                cycle_label=_CYCLE_ES.get(cyc, cyc),
            ),
        )

    month_expenses = 0.0
    for t in txs:
        if t.type != "expense":
            continue
        if not (t.date or "").startswith(month_prefix):
            continue
        month_expenses += float(t.amount or 0)

    util_pct: float | None = None
    points_to_thr: float | None = None
    if monthly_income_ref > 0.009:
        util_pct = round((month_expenses / monthly_income_ref) * 100, 1)
        points_to_thr = round(float(prefs.budgetThreshold) - util_pct, 1)

    ant_txs = [
        t
        for t in txs
        if t.type == "expense"
        and bool(getattr(t, "is_ant", False))
        and (t.date or "").startswith(month_prefix)
    ]
    ant_total = sum(float(t.amount or 0) for t in ant_txs)
    recent: list[tuple[str, float]] = []
    for t in sorted(ant_txs, key=lambda x: (x.date or ""), reverse=True)[:5]:
        desc = (t.description or "").strip() or "Sin descripción"
        if len(desc) > 72:
            desc = desc[:69] + "…"
        recent.append((desc, float(t.amount or 0)))

    budget_snap = AlertsPreviewBudget(
        monthly_income_ref=monthly_income_ref,
        month_expenses_total=round(month_expenses, 2),
        utilization_pct=util_pct,
        threshold_pct=int(prefs.budgetThreshold),
        points_to_threshold_pct=points_to_thr,
    )

    ant_snap = AlertsPreviewAnt(
        count_month=len(ant_txs),
        total_month=round(ant_total, 2),
        recent=recent,
    )

    return AlertsPreviewSnapshot(
        payments=payments[:40],
        salaries=salaries[:20],
        budget=budget_snap,
        ant=ant_snap,
    )
