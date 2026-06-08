from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import schemas
from app.auth import get_current_user
from app.database import get_db
from app.models import Budget, Transaction, User
from app.services import (
    CHANCHITO_BOX_ID,
    CHANCHITO_CATEGORY,
    LOCKED_CATEGORY_NAMES,
    budget_to_out,
    current_calendar_month_prefix,
    default_budget_categories,
    ensure_budget_defaults,
    month_income_sum_from_transactions,
)

router = APIRouter(prefix="/budget", tags=["budget"])


def _merged_categories_preserving_locked(row: Budget | None, incoming: dict[str, float]) -> dict[str, float]:
    merged = dict(incoming)
    prev = dict(row.categories or {}) if row else {}
    defaults = default_budget_categories()
    for name in LOCKED_CATEGORY_NAMES:
        if name not in merged:
            merged[name] = float(prev.get(name, defaults.get(name, 0.0)))
    return merged


def _category_meta_after_put(row: Budget | None, payload: schemas.BudgetUpdate, names: dict[str, float]) -> dict[str, dict]:
    prev_meta_raw = dict(row.category_meta or {}) if row and isinstance(row.category_meta, dict) else {}
    out: dict[str, dict] = {}
    incoming_meta = payload.categoryMeta or {}
    for name in names:
        prev_m_raw = prev_meta_raw.get(name)
        prev_m = prev_m_raw if isinstance(prev_m_raw, dict) else {}
        item = incoming_meta.get(name)
        enabled = bool(item.enabled if item else prev_m.get("enabled", True))
        entry: dict = {}
        if name in LOCKED_CATEGORY_NAMES:
            entry["enabled"] = True
            entry["lockedName"] = True
        else:
            entry["enabled"] = enabled
        if item and item.color and str(item.color).strip():
            entry["color"] = str(item.color).strip()
        elif prev_m.get("color") and str(prev_m["color"]).strip():
            entry["color"] = str(prev_m["color"]).strip()
        fields_set = getattr(item, "model_fields_set", set()) if item else set()
        if name == CHANCHITO_CATEGORY:
            entry["bucket"] = CHANCHITO_BOX_ID
        elif item and "bucket" in fields_set:
            bk = item.bucket
            if isinstance(bk, str) and bk.strip():
                entry["bucket"] = bk.strip()[:16]
        elif isinstance(prev_m.get("bucket"), str) and str(prev_m["bucket"]).strip():
            entry["bucket"] = str(prev_m["bucket"]).strip()[:16]
        out[name] = entry
    return out


@router.get("", response_model=schemas.BudgetOut)
def get_budget(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> schemas.BudgetOut:
    row = db.query(Budget).filter(Budget.user_id == user.id).first()
    if row is None:
        row = Budget(
            user_id=user.id,
            monthly_income=0,
            categories=default_budget_categories(),
        )
        db.add(row)
        db.commit()
        db.refresh(row)
    txs = db.query(Transaction).filter(Transaction.user_id == user.id).all()
    auto_income = month_income_sum_from_transactions(txs, current_calendar_month_prefix())
    if auto_income > 0 and abs(float(row.monthly_income) - auto_income) > 0.009:
        row.monthly_income = auto_income
        db.commit()
        db.refresh(row)
    ensure_budget_defaults(db, row)
    return budget_to_out(row)


@router.put("", response_model=schemas.BudgetOut)
def put_budget(
    payload: schemas.BudgetUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> schemas.BudgetOut:
    row = db.query(Budget).filter(Budget.user_id == user.id).first()
    txs = db.query(Transaction).filter(Transaction.user_id == user.id).all()
    auto_income = month_income_sum_from_transactions(txs, current_calendar_month_prefix())

    merged_categories = _merged_categories_preserving_locked(row, payload.categories)
    if row is None:
        row = Budget(
            user_id=user.id,
            monthly_income=auto_income if auto_income > 0 else payload.monthlyIncome,
            categories=merged_categories,
        )
        db.add(row)
    else:
        row.categories = merged_categories
        if auto_income > 0:
            row.monthly_income = auto_income
        # Si no hay ingresos en el mes, no pisamos monthly_income con el payload (evita valores viejos del cliente).

    meta_dict = _category_meta_after_put(row, payload, merged_categories)
    row.category_meta = meta_dict
    db.commit()
    db.refresh(row)
    return budget_to_out(row)
