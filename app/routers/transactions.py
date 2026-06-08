from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app import schemas
from app.auth import get_current_user
from app.database import get_db
from app.models import Budget, Transaction, User
from app.services import (
    SYSTEM_TRANSFER_CATEGORY,
    assign_sort_order_on_create,
    ensure_budget_defaults,
    reorder_month_transaction,
    resolve_bucket_for_category,
    sync_budget_monthly_income_from_transactions,
    transaction_to_out,
)

router = APIRouter(prefix="/transactions", tags=["transactions"])


def _get_user_budget(db: Session, user_id: int) -> Budget | None:
    row = db.query(Budget).filter(Budget.user_id == user_id).first()
    if row is None:
        return None
    ensure_budget_defaults(db, row)
    return row


@router.get("", response_model=list[schemas.TransactionOut])
def list_transactions(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[schemas.TransactionOut]:
    rows = (
        db.query(Transaction)
        .filter(Transaction.user_id == user.id)
        .order_by(Transaction.created_at.desc(), Transaction.date.desc(), Transaction.id.desc())
        .all()
    )
    return [transaction_to_out(t) for t in rows]


@router.post("", response_model=schemas.TransactionOut)
def create_transaction(
    payload: schemas.TransactionCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> schemas.TransactionOut:
    status_val = payload.status
    if payload.type in ("income", "transfer"):
        status_val = "paid"
    category = SYSTEM_TRANSFER_CATEGORY if payload.type == "transfer" else payload.category
    row = Transaction(
        id=str(uuid.uuid4()),
        user_id=user.id,
        type=payload.type,
        category=category,
        amount=payload.amount,
        date=payload.date,
        description=payload.description,
        is_fixed=payload.isFixed,
        is_ant=payload.isAnt,
        status=status_val,
        bucket=payload.bucket,
        to_bucket=payload.toBucket if payload.type == "transfer" else None,
        created_at=datetime.now(UTC),
    )
    db.add(row)
    assign_sort_order_on_create(db, user.id, row)
    db.commit()
    db.refresh(row)
    return transaction_to_out(row)


@router.post("/{transaction_id}/reorder", response_model=schemas.MessageResponse)
def reorder_transaction(
    transaction_id: str,
    body: schemas.TransactionReorderBody,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> schemas.MessageResponse:
    row = (
        db.query(Transaction)
        .filter(Transaction.id == transaction_id, Transaction.user_id == user.id)
        .first()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Transacción no encontrada")
    if row.type == "transfer":
        raise HTTPException(status_code=400, detail="Los traspasos no se pueden reordenar")
    try:
        if body.direction is None and body.target_index is None:
            raise HTTPException(status_code=400, detail="Indique direction o targetIndex")
        reorder_month_transaction(
            db,
            user.id,
            transaction_id,
            direction=body.direction,
            target_index=body.target_index,
            year=body.year,
            month=body.month,
        )
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return schemas.MessageResponse(message="ok")


@router.patch("/{transaction_id}", response_model=schemas.TransactionOut)
def patch_transaction(
    transaction_id: str,
    body: schemas.TransactionUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> schemas.TransactionOut:
    row = (
        db.query(Transaction)
        .filter(Transaction.id == transaction_id, Transaction.user_id == user.id)
        .first()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Transacción no encontrada")
    if row.type == "transfer":
        raise HTTPException(status_code=400, detail="Los traspasos internos no se pueden editar desde aquí")

    fields_set = body.model_fields_set
    if not fields_set:
        raise HTTPException(status_code=400, detail="No hay cambios para guardar")

    budget_row = _get_user_budget(db, user.id)
    categories = dict(budget_row.categories or {}) if budget_row else {}

    if "description" in fields_set and body.description is not None:
        row.description = body.description.strip()
    if "amount" in fields_set and body.amount is not None:
        row.amount = float(body.amount)
    if "date" in fields_set and body.date is not None:
        row.date = body.date.strip()
    if "status" in fields_set and body.status is not None:
        row.status = body.status
    if "category" in fields_set and body.category is not None:
        next_category = body.category.strip()
        if next_category not in categories:
            raise HTTPException(status_code=400, detail="Categoría no válida")
        if next_category in {SYSTEM_TRANSFER_CATEGORY, *{"Transferir saldo", "Transacciones entre cuentas"}}:
            raise HTTPException(status_code=400, detail="Esta categoría no se puede asignar manualmente")
        row.category = next_category
        row.bucket = resolve_bucket_for_category(budget_row, next_category)

    db.add(row)
    db.commit()
    db.refresh(row)

    if budget_row is not None:
        txs = db.query(Transaction).filter(Transaction.user_id == user.id).all()
        sync_budget_monthly_income_from_transactions(db, budget_row, txs)

    return transaction_to_out(row)


@router.delete("/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(
    transaction_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    row = (
        db.query(Transaction)
        .filter(Transaction.id == transaction_id, Transaction.user_id == user.id)
        .first()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Transacción no encontrada")
    db.delete(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
