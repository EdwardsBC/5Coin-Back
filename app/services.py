from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy.orm import Session

from app import schemas
from app.models import Budget, Goal, PlannedPayment, SalaryProfile, Transaction, User
from app.uploads import public_photo_url

# Categorías de nombre fijo (no eliminar / no renombrar; el color sí).
LOCKED_CATEGORY_NAMES = frozenset({
    "Sueldo",
    "Extras",
    "Pagos",
    "Gastos",
    "Chanchito",
    "Transacciones",
})

CHANCHITO_CATEGORY = "Chanchito"

LEGACY_TRANSFER_CATEGORY_NAMES = frozenset({"Transferir saldo", "Transacciones entre cuentas"})
SYSTEM_TRANSFER_CATEGORY = "Transacciones"

# Las 4 categorías operativas empiezan en Caja; el usuario puede moverlas en Control.
DEFAULT_CASH_BUCKET_CATEGORIES = frozenset({"Sueldo", "Extras", "Pagos", "Gastos"})


def default_budget_categories() -> dict[str, float]:
    """Presupuesto inicial: categorías internas fijas del sistema."""
    return {
        "Sueldo": 0.0,
        "Extras": 0.0,
        "Pagos": 0.0,
        "Gastos": 0.0,
        CHANCHITO_CATEGORY: 0.0,
        SYSTEM_TRANSFER_CATEGORY: 0.0,
    }


def current_calendar_month_prefix() -> str:
    """YYYY-MM en calendario del servidor (alineado con fechas guardadas en transacciones)."""
    d = date.today()
    return f"{d.year}-{d.month:02d}"


def month_income_sum_from_transactions(txs: list[Transaction], month_prefix: str) -> float:
    return sum(
        float(t.amount) for t in txs if t.type == "income" and (t.date or "").startswith(month_prefix)
    )


def sync_budget_monthly_income_from_transactions(db: Session, budget_row: Budget, txs: list[Transaction]) -> bool:
    """
    Actualiza dec_monthly_income con la suma de ingresos del mes calendario actual cuando sea > 0.
    Así el presupuesto refleja ingresos reales sin depender de un valor manual obsoleto.
    """
    prefix = current_calendar_month_prefix()
    total = month_income_sum_from_transactions(txs, prefix)
    if total <= 0:
        return False
    if abs(float(budget_row.monthly_income) - total) <= 0.009:
        return False
    budget_row.monthly_income = total
    db.add(budget_row)
    db.commit()
    db.refresh(budget_row)
    return True


ALLOWED_DISPLAY_COUNTRIES = frozenset(
    {
        "PE",
        "MX",
        "AR",
        "CO",
        "CL",
        "EC",
        "BO",
        "PY",
        "UY",
        "BR",
        "CR",
        "PA",
        "GT",
        "HN",
        "SV",
        "NI",
        "DO",
        "PR",
        "VE",
    }
)
ALLOWED_FAVORITE_PATHS = frozenset(
    {
        "/",
        "/transactions",
        "/salary",
        "/side-hustles",
        "/payments",
        "/expenses",
        "/savings-review",
        "/savings",
        "/categories",
        "/simulator",
        "/goals",
    }
)
ALLOWED_USER_RULES = frozenset({"50/30/20", "70/20/10", "60/20/20", "manual"})
DEFAULT_BOX_ID = "cash"
DEFAULT_BOX_NAME = "Caja"
CHANCHITO_BOX_ID = "piggybank"
CHANCHITO_BOX_NAME = "Chanchito"
LEGACY_PIGGY_BUCKET = "savings"
SYSTEM_CATEGORY_BUCKET_DEFAULTS = {
    "Sueldo": DEFAULT_BOX_ID,
    "Extras": DEFAULT_BOX_ID,
    "Pagos": DEFAULT_BOX_ID,
    "Gastos": DEFAULT_BOX_ID,
    CHANCHITO_CATEGORY: CHANCHITO_BOX_ID,
}


def _clean_savings_account_row(row: dict) -> dict | None:
    sid = row.get("id")
    name = row.get("name")
    amount = row.get("amount", 0)
    start_date = row.get("startDate", "")
    if not isinstance(sid, str) or not sid.strip():
        return None
    if not isinstance(name, str) or not name.strip():
        return None
    try:
        amount_num = float(amount)
    except (TypeError, ValueError):
        amount_num = 0.0
    is_goal = row.get("isGoal") is True
    goal_target: float | None = None
    if is_goal:
        try:
            gt = float(row.get("goalTarget", 0))
            if gt > 0:
                goal_target = gt
        except (TypeError, ValueError):
            goal_target = None
    cleaned: dict = {
        "id": sid.strip(),
        "name": name.strip(),
        "startDate": str(start_date).strip(),
        "amount": max(0.0, amount_num),
        "isGoal": is_goal,
    }
    if is_goal and goal_target is not None:
        cleaned["goalTarget"] = goal_target
    return cleaned


def _default_budget_boxes() -> list[dict]:
    return [
        {"id": DEFAULT_BOX_ID, "name": DEFAULT_BOX_NAME},
        {"id": CHANCHITO_BOX_ID, "name": CHANCHITO_BOX_NAME},
    ]


def _clean_budget_box_row(row: dict) -> dict | None:
    raw_id = row.get("id")
    raw_name = row.get("name")
    if not isinstance(raw_id, str) or not raw_id.strip():
        return None
    if not isinstance(raw_name, str) or not raw_name.strip():
        return None
    box_id = raw_id.strip()[:16]
    box_name = raw_name.strip()[:48]
    if not box_id or not box_name:
        return None
    return {"id": box_id, "name": box_name}


def _default_preferences_dict(rule: str = "50/30/20", distribution_locked: bool = False) -> dict:
    safe_rule = rule if rule in ALLOWED_USER_RULES else "50/30/20"
    return {
        "rule": safe_rule,
        "distributionLocked": bool(distribution_locked),
        "displayCountry": "PE",
        "favorites": [],
        "boxes": _default_budget_boxes(),
        "savingsAccounts": [{"id": "default", "name": "Ahorros", "startDate": date.today().isoformat(), "amount": 0}],
        "alerts": {
            "paymentDaysBefore": 3,
            "salaryDaysBefore": 1,
            "budgetThreshold": 80,
            "antExpenseAlert": True,
        },
    }


def merge_stored_preferences_for_user(user: User) -> dict:
    base = _default_preferences_dict(user.rule, distribution_locked=False)
    raw = user.preferences if isinstance(user.preferences, dict) else {}
    if user.rule in ALLOWED_USER_RULES:
        base["rule"] = user.rule
    if isinstance(raw.get("rule"), str) and raw["rule"] in ALLOWED_USER_RULES:
        base["rule"] = raw["rule"]
    raw_distribution_locked = raw.get("distributionLocked")
    if isinstance(raw_distribution_locked, bool):
        base["distributionLocked"] = raw_distribution_locked
    elif base["rule"] in {"70/20/10", "60/20/20", "manual"}:
        base["distributionLocked"] = True
    alerts_in = raw.get("alerts") if isinstance(raw.get("alerts"), dict) else {}
    base["alerts"] = {**base["alerts"], **alerts_in}
    dc = raw.get("displayCountry")
    if isinstance(dc, str) and dc in ALLOWED_DISPLAY_COUNTRIES:
        base["displayCountry"] = dc
    fav = raw.get("favorites")
    if isinstance(fav, list):
        base["favorites"] = [
            p for p in fav if isinstance(p, str) and p in ALLOWED_FAVORITE_PATHS
        ][:5]
    raw_boxes = raw.get("boxes")
    if isinstance(raw_boxes, list):
        cleaned_boxes: list[dict] = []
        seen_box_ids: set[str] = set()
        for row in raw_boxes:
            if not isinstance(row, dict):
                continue
            item = _clean_budget_box_row(row)
            if item and item["id"] not in seen_box_ids:
                cleaned_boxes.append(item)
                seen_box_ids.add(item["id"])
        if cleaned_boxes:
            if not any(box["id"] == DEFAULT_BOX_ID for box in cleaned_boxes):
                cleaned_boxes.insert(0, {"id": DEFAULT_BOX_ID, "name": DEFAULT_BOX_NAME})
            if not any(box["id"] == CHANCHITO_BOX_ID for box in cleaned_boxes):
                cash_idx = next((i for i, box in enumerate(cleaned_boxes) if box["id"] == DEFAULT_BOX_ID), -1)
                insert_at = cash_idx + 1 if cash_idx >= 0 else 0
                cleaned_boxes.insert(insert_at, {"id": CHANCHITO_BOX_ID, "name": CHANCHITO_BOX_NAME})
            base["boxes"] = cleaned_boxes
    savings_accounts = raw.get("savingsAccounts")
    if isinstance(savings_accounts, list):
        cleaned: list[dict] = []
        for row in savings_accounts:
            if not isinstance(row, dict):
                continue
            item = _clean_savings_account_row(row)
            if item:
                cleaned.append(item)
        if cleaned:
            base["savingsAccounts"] = cleaned
    return base


def has_saved_budget_boxes(user: User) -> bool:
    raw = user.preferences if isinstance(user.preferences, dict) else {}
    raw_boxes = raw.get("boxes")
    if not isinstance(raw_boxes, list):
        return False
    return any(isinstance(row, dict) and _clean_budget_box_row(row) for row in raw_boxes)


def user_to_profile(user: User) -> schemas.UserProfile:
    merged = merge_stored_preferences_for_user(user)
    a = merged["alerts"]
    dc = str(merged.get("displayCountry", "PE"))
    if dc not in ALLOWED_DISPLAY_COUNTRIES:
        dc = "PE"
    return schemas.UserProfile(
        name=user.name,
        email=user.email,
        emailVerified=bool(user.email_verified),
        role=user.role if user.role in ("admin", "user", "premium") else "user",
        photoUrl=public_photo_url(user.photo_url),
        preferences=schemas.UserPreferencesOut(
            rule=merged["rule"],  # type: ignore[arg-type]
            distributionLocked=bool(merged.get("distributionLocked", False)),
            displayCountry=dc,
            favorites=list(merged.get("favorites", [])),
            boxes=list(merged.get("boxes", _default_budget_boxes())),
            savingsAccounts=list(merged.get("savingsAccounts", [])),
            alerts=schemas.UserAlertsOut(
                paymentDaysBefore=int(a.get("paymentDaysBefore", 3)),
                salaryDaysBefore=int(a.get("salaryDaysBefore", 1)),
                budgetThreshold=int(a.get("budgetThreshold", 80)),
                antExpenseAlert=bool(a.get("antExpenseAlert", True)),
            ),
        ),
    )


def apply_user_patch(user: User, patch: schemas.UserPatchMe) -> None:
    if patch.name is not None:
        user.name = patch.name.strip() or user.name
    if patch.photoUrl is not None:
        user.photo_url = patch.photoUrl.strip() or None
    if patch.preferences is not None and isinstance(patch.preferences, dict):
        cur = merge_stored_preferences_for_user(user)
        current_rule = cur["rule"]
        distribution_locked = bool(cur.get("distributionLocked", False))
        requested_rule = patch.preferences.get("rule")
        requested_lock = patch.preferences.get("distributionLocked")
        redistribute_to_cash = patch.preferences.get("redistributeToCash") is True
        is_first_distribution_selection = (
            distribution_locked is False
            and requested_lock is True
            and requested_rule in ALLOWED_USER_RULES
        )
        if "distributionLocked" in patch.preferences:
            if requested_lock is False and distribution_locked:
                raise ValueError("La distribución elegida no se puede desbloquear.")
            if requested_lock is True and not distribution_locked and not is_first_distribution_selection:
                cur["distributionLocked"] = True
                distribution_locked = True
        if "rule" in patch.preferences and patch.preferences["rule"] in ALLOWED_USER_RULES:
            next_rule = patch.preferences["rule"]
            if (
                distribution_locked is False
                and next_rule != current_rule
                and is_first_distribution_selection is False
            ):
                raise ValueError("Debes confirmar tu distribución para dejarla bloqueada.")
            if (
                distribution_locked
                and next_rule != current_rule
                and not is_first_distribution_selection
                and not redistribute_to_cash
            ):
                raise ValueError("Para cambiar la distribución debes aceptar que todo el dinero distribuido regresará a Caja.")
            cur["rule"] = next_rule
        if is_first_distribution_selection:
            cur["distributionLocked"] = True
        if isinstance(patch.preferences.get("alerts"), dict):
            cur["alerts"] = {**cur["alerts"], **patch.preferences["alerts"]}
        if "displayCountry" in patch.preferences:
            dc = patch.preferences["displayCountry"]
            if isinstance(dc, str) and dc in ALLOWED_DISPLAY_COUNTRIES:
                cur["displayCountry"] = dc
        if isinstance(patch.preferences.get("favorites"), list):
            cur["favorites"] = [
                p
                for p in patch.preferences["favorites"]
                if isinstance(p, str) and p in ALLOWED_FAVORITE_PATHS
            ][:5]
        if isinstance(patch.preferences.get("boxes"), list):
            cleaned_boxes: list[dict] = []
            seen_box_ids: set[str] = set()
            for row in patch.preferences["boxes"]:
                if not isinstance(row, dict):
                    continue
                item = _clean_budget_box_row(row)
                if item and item["id"] not in seen_box_ids:
                    cleaned_boxes.append(item)
                    seen_box_ids.add(item["id"])
            if not cleaned_boxes:
                raise ValueError("Debes conservar al menos una caja.")
            if not any(box["id"] == DEFAULT_BOX_ID for box in cleaned_boxes):
                cleaned_boxes.insert(0, {"id": DEFAULT_BOX_ID, "name": DEFAULT_BOX_NAME})
            if not any(box["id"] == CHANCHITO_BOX_ID for box in cleaned_boxes):
                cash_idx = next((i for i, box in enumerate(cleaned_boxes) if box["id"] == DEFAULT_BOX_ID), -1)
                insert_at = cash_idx + 1 if cash_idx >= 0 else 0
                cleaned_boxes.insert(insert_at, {"id": CHANCHITO_BOX_ID, "name": CHANCHITO_BOX_NAME})
            cur["boxes"] = cleaned_boxes
        if isinstance(patch.preferences.get("savingsAccounts"), list):
            cleaned: list[dict] = []
            for row in patch.preferences["savingsAccounts"]:
                if not isinstance(row, dict):
                    continue
                item = _clean_savings_account_row(row)
                if item:
                    cleaned.append(item)
            if cleaned:
                cur["savingsAccounts"] = cleaned
        user.preferences = cur
        user.rule = cur["rule"]


def migrate_user_transactions_to_cash(db: Session, user_id: int) -> None:
    rows = db.query(Transaction).filter(Transaction.user_id == user_id).all()
    for tx in rows:
        tx.bucket = "cash"
        if tx.type == "transfer":
            tx.to_bucket = "cash"
        else:
            tx.to_bucket = None
        db.add(tx)


def apply_all_category_buckets_to_cash(budget_row: Budget) -> None:
    cats = dict(budget_row.categories or {})
    raw_meta_obj = budget_row.category_meta
    meta: dict = dict(raw_meta_obj) if isinstance(raw_meta_obj, dict) else {}
    for name in cats:
        m_in = meta.get(name)
        m = dict(m_in) if isinstance(m_in, dict) else {}
        if name in LOCKED_CATEGORY_NAMES:
            m["enabled"] = True
            m["lockedName"] = True
        m["bucket"] = CHANCHITO_BOX_ID if name == CHANCHITO_CATEGORY else DEFAULT_BOX_ID
        meta[name] = m
    budget_row.category_meta = meta


def migrate_user_to_single_cash_box(db: Session, user: User, budget_row: Budget) -> None:
    merged = merge_stored_preferences_for_user(user)
    merged["boxes"] = _default_budget_boxes()
    user.preferences = merged
    migrate_user_transactions_to_cash(db, user.id)
    apply_all_category_buckets_to_cash(budget_row)
    db.add(user)
    db.add(budget_row)
    db.commit()
    db.refresh(user)
    db.refresh(budget_row)


def payment_to_out(p: PlannedPayment) -> schemas.PlannedPaymentOut:
    wd = p.weekly_days if isinstance(p.weekly_days, list) else None
    st = p.status if p.status in ("paid", "pending", "overdue") else "pending"
    li = p.late_fee_interval if p.late_fee_interval in ("daily", "weekly", "monthly", "once") else "once"
    bk = str(getattr(p, "bucket", None) or DEFAULT_BOX_ID).strip()[:16] or DEFAULT_BOX_ID
    cat = getattr(p, "category", None) or "Pagos"
    if not isinstance(cat, str) or not cat.strip():
        cat = "Pagos"
    custom = p.custom_pay_dates if isinstance(p.custom_pay_dates, dict) else None
    return schemas.PlannedPaymentOut(
        id=p.id,
        title=p.title,
        description=p.description or "",
        amount=float(p.amount),
        cycle=p.cycle,
        weeklyDays=wd,
        dayOfMonth=p.day_of_month,
        monthOfYear=p.month_of_year,
        dueDate=p.due_date,
        status=st,  # type: ignore[arg-type]
        enabled=bool(p.enabled),
        lateFee=float(p.late_fee or 0),
        lateFeeInterval=li,  # type: ignore[arg-type]
        category=cat.strip(),
        bucket=bk,  # type: ignore[arg-type]
        customPayDates=custom,
        autoCredit=bool(getattr(p, "auto_credit", False)),
    )


def salary_to_out(s: SalaryProfile) -> schemas.SalaryProfileOut:
    custom = s.custom_pay_dates if isinstance(s.custom_pay_dates, dict) else None
    return schemas.SalaryProfileOut(
        id=s.id,
        name=s.name,
        grossAmount=float(s.gross_amount),
        netAmount=float(s.net_amount),
        payCycle=s.pay_cycle,
        payDay=s.pay_day,
        customPayDates=custom,
        lastPayDate=s.last_pay_date,
        enabled=bool(getattr(s, "enabled", True)),
        autoCredit=bool(getattr(s, "auto_credit", False)),
    )


def _parse_planned_due_date(raw: str | None) -> date | None:
    value = str(raw or "").strip()[:10]
    if len(value) < 10:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def paid_planned_payment_should_reset_to_pending(cycle: str | None, today: date, due: date) -> bool:
    """
    Tras marcar un pago recurrente como pagado, al iniciar el periodo del próximo vencimiento
    vuelve a quedar pendiente (p. ej. pagado el 31/may con vto. 29/jun → pendiente el 1/jun).
    """
    kind = str(cycle or "monthly").strip().lower()
    if kind == "daily":
        return today >= due
    if kind == "yearly":
        return today >= date(due.year, due.month, 1)
    # monthly, weekly, biweekly, last_day, custom
    return today >= date(due.year, due.month, 1)


def advance_paid_planned_payments_for_new_period(db: Session, user_id: int) -> None:
    today = date.today()
    rows = (
        db.query(PlannedPayment)
        .filter(
            PlannedPayment.user_id == user_id,
            PlannedPayment.enabled.is_(True),
            PlannedPayment.status == "paid",
        )
        .all()
    )
    changed = False
    for p in rows:
        due = _parse_planned_due_date(p.due_date)
        if due is None:
            continue
        if paid_planned_payment_should_reset_to_pending(p.cycle, today, due):
            p.status = "pending"
            changed = True
    if changed:
        db.commit()


def mark_overdue_planned_payments(db: Session, user_id: int) -> None:
    today = date.today().isoformat()
    rows = db.query(PlannedPayment).filter(PlannedPayment.user_id == user_id).all()
    changed = False
    for p in rows:
        if p.enabled and p.status == "pending" and p.due_date < today:
            p.status = "overdue"
            changed = True
    if changed:
        db.commit()


def budget_to_out(b: Budget) -> schemas.BudgetOut:
    cats = {k: float(v) for k, v in (b.categories or {}).items()}
    raw_meta = b.category_meta if isinstance(b.category_meta, dict) else {}
    meta: dict[str, schemas.CategoryMetaEntry] = {}
    for name in cats:
        row = raw_meta.get(name)
        if isinstance(row, dict):
            en = bool(row.get("enabled", True))
            col = row.get("color")
            cstr = str(col).strip() if col is not None and str(col).strip() else None
            locked = bool(row.get("lockedName")) or name in LOCKED_CATEGORY_NAMES
            raw_bk = row.get("bucket")
            bk = str(raw_bk).strip()[:16] if isinstance(raw_bk, str) and str(raw_bk).strip() else None
            meta[name] = schemas.CategoryMetaEntry(enabled=en, color=cstr, lockedName=locked, bucket=bk)
        else:
            locked = name in LOCKED_CATEGORY_NAMES
            meta[name] = schemas.CategoryMetaEntry(enabled=True, lockedName=locked)
    return schemas.BudgetOut(
        monthlyIncome=float(b.monthly_income),
        categories=cats,
        categoryMeta=meta,
    )


def ensure_budget_defaults(db: Session, budget_row: Budget) -> None:
    """Completa categorías por defecto y marca metadatos de categorías sistema."""
    defs = default_budget_categories()
    cats = dict(budget_row.categories or {})
    raw_meta_obj = budget_row.category_meta
    meta: dict = dict(raw_meta_obj) if isinstance(raw_meta_obj, dict) else {}
    changed = False

    # Migrar nombres legados de traslados.
    for legacy_name in LEGACY_TRANSFER_CATEGORY_NAMES:
        if legacy_name in cats:
            legacy_value = float(cats.pop(legacy_name))
            if SYSTEM_TRANSFER_CATEGORY not in cats:
                cats[SYSTEM_TRANSFER_CATEGORY] = legacy_value
            changed = True
        if legacy_name in meta:
            legacy_meta = dict(meta.pop(legacy_name))
            if SYSTEM_TRANSFER_CATEGORY not in meta:
                meta[SYSTEM_TRANSFER_CATEGORY] = legacy_meta
            changed = True

    for name, lim in defs.items():
        if name not in cats:
            cats[name] = float(lim)
            changed = True
    for name in LOCKED_CATEGORY_NAMES:
        if name not in cats:
            cats[name] = float(defs.get(name, 0.0))
            changed = True
        m_in = meta.get(name)
        m = dict(m_in) if isinstance(m_in, dict) else {}
        if m.get("enabled") is not True or not m.get("lockedName"):
            m["enabled"] = True
            m["lockedName"] = True
            meta[name] = m
            changed = True
        if "bucket" not in m or not isinstance(m.get("bucket"), str) or not str(m.get("bucket")).strip():
            m["bucket"] = (
                CHANCHITO_BOX_ID if name == CHANCHITO_CATEGORY else DEFAULT_BOX_ID
            )
            meta[name] = m
            changed = True
        elif name == CHANCHITO_CATEGORY and str(m.get("bucket")).strip() != CHANCHITO_BOX_ID:
            m["bucket"] = CHANCHITO_BOX_ID
            meta[name] = m
            changed = True
    if changed:
        budget_row.categories = cats
        budget_row.category_meta = meta
        db.add(budget_row)
        db.commit()
        db.refresh(budget_row)

    # Actualizar transacciones con categoría legada de traslados.
    user_id = budget_row.user_id
    legacy_txs = (
        db.query(Transaction)
        .filter(Transaction.user_id == user_id, Transaction.category.in_(tuple(LEGACY_TRANSFER_CATEGORY_NAMES)))
        .all()
    )
    if legacy_txs:
        for tx in legacy_txs:
            tx.category = SYSTEM_TRANSFER_CATEGORY
            db.add(tx)
        db.commit()


def resolve_bucket_for_category(budget_row: Budget | None, category_name: str) -> str:
    """Caja asignada a la categoría según metadatos del presupuesto."""
    if category_name == CHANCHITO_CATEGORY:
        return CHANCHITO_BOX_ID
    if category_name in DEFAULT_CASH_BUCKET_CATEGORIES:
        return DEFAULT_BOX_ID
    if budget_row is None:
        return DEFAULT_BOX_ID
    raw_meta = budget_row.category_meta if isinstance(budget_row.category_meta, dict) else {}
    row = raw_meta.get(category_name)
    if isinstance(row, dict):
        bk = row.get("bucket")
        if isinstance(bk, str) and bk.strip():
            return bk.strip()[:16]
    return DEFAULT_BOX_ID


def _normalize_bucket_id(raw: str | None) -> str:
    value = str(raw or "").strip()[:16]
    if not value or value == LEGACY_PIGGY_BUCKET:
        return CHANCHITO_BOX_ID if value == LEGACY_PIGGY_BUCKET else DEFAULT_BOX_ID
    return value


def migrate_legacy_piggy_transactions(db: Session, user_id: int) -> None:
    rows = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user_id,
            (Transaction.bucket == LEGACY_PIGGY_BUCKET) | (Transaction.to_bucket == LEGACY_PIGGY_BUCKET),
        )
        .all()
    )
    if not rows:
        return
    for tx in rows:
        if tx.bucket == LEGACY_PIGGY_BUCKET:
            tx.bucket = CHANCHITO_BOX_ID
        if tx.to_bucket == LEGACY_PIGGY_BUCKET:
            tx.to_bucket = CHANCHITO_BOX_ID
        db.add(tx)
    db.commit()


def ensure_user_system_boxes(db: Session, user: User) -> None:
    merged = merge_stored_preferences_for_user(user)
    next_boxes = list(merged.get("boxes", _default_budget_boxes()))
    changed = False
    if not any(isinstance(row, dict) and row.get("id") == DEFAULT_BOX_ID for row in next_boxes):
        next_boxes.insert(0, {"id": DEFAULT_BOX_ID, "name": DEFAULT_BOX_NAME})
        changed = True
    if not any(isinstance(row, dict) and row.get("id") == CHANCHITO_BOX_ID for row in next_boxes):
        cash_idx = next((i for i, row in enumerate(next_boxes) if row.get("id") == DEFAULT_BOX_ID), -1)
        insert_at = cash_idx + 1 if cash_idx >= 0 else 0
        next_boxes.insert(insert_at, {"id": CHANCHITO_BOX_ID, "name": CHANCHITO_BOX_NAME})
        changed = True
    if changed:
        merged["boxes"] = next_boxes
        user.preferences = merged
        db.add(user)
        db.commit()
        db.refresh(user)


def transaction_display_sort_key(t: Transaction) -> tuple[int | float, ...]:
    """Menor valor = más arriba en Movimientos (orden manual o por creación)."""
    raw_order = getattr(t, "sort_order", None)
    if raw_order is not None:
        return (0, int(raw_order))
    created = getattr(t, "created_at", None)
    ts = -created.timestamp() if created is not None else 0.0
    return (1, ts, str(t.date or ""), str(t.id or ""))


def assign_sort_order_on_create(db: Session, user_id: int, row: Transaction) -> None:
    if row.type == "transfer":
        return
    prefix = str(row.date or "")[:7]
    if len(prefix) < 7:
        return
    same_month = [
        t
        for t in db.query(Transaction).filter(Transaction.user_id == user_id).all()
        if t.id != row.id and t.type != "transfer" and str(t.date or "").startswith(prefix)
    ]
    if not any(getattr(t, "sort_order", None) is not None for t in same_month):
        return
    for t in same_month:
        if t.sort_order is not None:
            t.sort_order = int(t.sort_order) + 1
            db.add(t)
    row.sort_order = 0


def reorder_month_transaction(
    db: Session,
    user_id: int,
    transaction_id: str,
    *,
    direction: str | None = None,
    target_index: int | None = None,
    year: int,
    month: int,
) -> None:
    prefix = f"{year:04d}-{month:02d}"
    rows = [
        t
        for t in db.query(Transaction).filter(Transaction.user_id == user_id).all()
        if t.type != "transfer" and str(t.date or "").startswith(prefix)
    ]
    if not rows:
        raise ValueError("No hay movimientos en este periodo")
    rows.sort(key=transaction_display_sort_key)
    idx = next((i for i, t in enumerate(rows) if t.id == transaction_id), -1)
    if idx < 0:
        raise ValueError("Transacción no encontrada en este periodo")
    if target_index is not None:
        ti = int(target_index)
        if ti < 0 or ti >= len(rows):
            raise ValueError("Índice inválido")
        if ti != idx:
            row_item = rows.pop(idx)
            rows.insert(ti, row_item)
    elif direction == "up":
        if idx <= 0:
            raise ValueError("El movimiento ya está al inicio")
        rows[idx], rows[idx - 1] = rows[idx - 1], rows[idx]
    elif direction == "down":
        if idx >= len(rows) - 1:
            raise ValueError("El movimiento ya está al final")
        rows[idx], rows[idx + 1] = rows[idx + 1], rows[idx]
    else:
        raise ValueError("Indique direction o targetIndex")
    for i, t in enumerate(rows):
        t.sort_order = i
        db.add(t)


def transaction_to_out(t: Transaction) -> schemas.TransactionOut:
    raw_b = getattr(t, "bucket", None) or DEFAULT_BOX_ID
    bucket = _normalize_bucket_id(str(raw_b))
    raw_tb = getattr(t, "to_bucket", None)
    to_bucket = (
        _normalize_bucket_id(str(raw_tb)) if isinstance(raw_tb, str) and str(raw_tb).strip() else None
    )
    ty = t.type if t.type in ("income", "expense", "transfer") else "expense"
    created = getattr(t, "created_at", None)
    created_at = created.isoformat() if created is not None else None
    return schemas.TransactionOut(
        id=t.id,
        type=ty,  # type: ignore[arg-type]
        category=t.category,
        amount=float(t.amount),
        date=t.date,
        description=t.description,
        isFixed=t.is_fixed,
        isAnt=t.is_ant,
        status=t.status,  # type: ignore[arg-type]
        bucket=bucket,  # type: ignore[arg-type]
        toBucket=to_bucket,  # type: ignore[arg-type]
        createdAt=created_at,
        sortOrder=getattr(t, "sort_order", None),
    )


def goal_to_out(g: Goal) -> schemas.GoalOut:
    return schemas.GoalOut(
        id=g.id,
        title=g.title,
        target=float(g.target),
        current=float(g.current),
        deadline=g.deadline or "",
        category=g.category,  # type: ignore[arg-type]
    )


def seed_demo_data_for_user(db: Session, user_id: int) -> None:
    today = date.today().isoformat()
    demos = [
        Transaction(
            id=str(uuid.uuid4()),
            user_id=user_id,
            type="expense",
            category="Pagos",
            amount=50,
            date=today,
            description="Luz",
            is_fixed=True,
            is_ant=False,
            status="pending",
            bucket="needs",
            to_bucket=None,
        ),
        Transaction(
            id=str(uuid.uuid4()),
            user_id=user_id,
            type="expense",
            category="Pagos",
            amount=30,
            date=today,
            description="Agua",
            is_fixed=True,
            is_ant=False,
            status="paid",
            bucket="needs",
            to_bucket=None,
        ),
        Transaction(
            id=str(uuid.uuid4()),
            user_id=user_id,
            type="income",
            category="Sueldo",
            amount=3500,
            date=today,
            description="Sueldo",
            is_fixed=True,
            is_ant=False,
            status="paid",
            bucket="cash",
            to_bucket=None,
        ),
    ]
    goals = [
        Goal(
            id=str(uuid.uuid4()),
            user_id=user_id,
            title="Fondo de Emergencia",
            target=5000,
            current=1500,
            deadline="2026-12-31",
            category="emergency",
        ),
        Goal(
            id=str(uuid.uuid4()),
            user_id=user_id,
            title="Nueva TV",
            target=2000,
            current=800,
            deadline="2026-08-15",
            category="purchase",
        ),
    ]
    for row in demos + goals:
        db.add(row)


def build_finance_state(db: Session, user: User) -> schemas.FinanceState:
    budget_row = db.query(Budget).filter(Budget.user_id == user.id).first()
    if budget_row is None:
        budget_row = Budget(
            user_id=user.id,
            monthly_income=0,
            categories=default_budget_categories(),
        )
        db.add(budget_row)
        db.commit()
        db.refresh(budget_row)

    ensure_budget_defaults(db, budget_row)
    ensure_user_system_boxes(db, user)
    migrate_legacy_piggy_transactions(db, user.id)
    if not has_saved_budget_boxes(user):
        migrate_user_to_single_cash_box(db, user, budget_row)

    txs = (
        db.query(Transaction)
        .filter(Transaction.user_id == user.id)
        .order_by(Transaction.created_at.desc(), Transaction.date.desc(), Transaction.id.desc())
        .all()
    )
    sync_budget_monthly_income_from_transactions(db, budget_row, txs)
    goals = db.query(Goal).filter(Goal.user_id == user.id).all()
    advance_paid_planned_payments_for_new_period(db, user.id)
    mark_overdue_planned_payments(db, user.id)
    payments = (
        db.query(PlannedPayment)
        .filter(PlannedPayment.user_id == user.id)
        .order_by(PlannedPayment.due_date.asc())
        .all()
    )
    salaries = db.query(SalaryProfile).filter(SalaryProfile.user_id == user.id).all()
    return schemas.FinanceState(
        user=user_to_profile(user),
        transactions=[transaction_to_out(t) for t in txs],
        goals=[goal_to_out(g) for g in goals],
        budget=budget_to_out(budget_row),
        payments=[payment_to_out(p) for p in payments],
        salaries=[salary_to_out(s) for s in salaries],
    )
