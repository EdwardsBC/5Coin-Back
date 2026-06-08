from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app import schemas
from app.auth import get_current_user
from app.database import get_db
from app.models import PlannedPayment, SalaryProfile, User
from app.services import payment_to_out, salary_to_out

router = APIRouter(prefix="/planner", tags=["planner"])


def _get_payment(db: Session, user_id: int, payment_id: str) -> PlannedPayment:
    row = (
        db.query(PlannedPayment)
        .filter(PlannedPayment.id == payment_id, PlannedPayment.user_id == user_id)
        .first()
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pago no encontrado")
    return row


def _get_salary(db: Session, user_id: int, salary_id: str) -> SalaryProfile:
    row = (
        db.query(SalaryProfile)
        .filter(SalaryProfile.id == salary_id, SalaryProfile.user_id == user_id)
        .first()
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sueldo no encontrado")
    return row


@router.post("/payments", response_model=schemas.PlannedPaymentOut)
def create_payment(
    payload: schemas.PlannedPaymentCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> schemas.PlannedPaymentOut:
    pid = str(uuid.uuid4())
    row = PlannedPayment(
        id=pid,
        user_id=user.id,
        title=payload.title,
        description=payload.description or "",
        amount=payload.amount,
        cycle=payload.cycle,
        weekly_days=payload.weeklyDays,
        day_of_month=payload.dayOfMonth,
        month_of_year=payload.monthOfYear,
        due_date=payload.dueDate,
        status=payload.status,
        enabled=payload.enabled,
        late_fee=payload.lateFee,
        late_fee_interval=payload.lateFeeInterval,
        category=(payload.category or "Pagos").strip() or "Pagos",
        bucket=payload.bucket,
        custom_pay_dates=payload.customPayDates,
        auto_credit=payload.autoCredit,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return payment_to_out(row)


@router.patch("/payments/{payment_id}", response_model=schemas.PlannedPaymentOut)
def update_payment(
    payment_id: str,
    payload: schemas.PlannedPaymentUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> schemas.PlannedPaymentOut:
    row = _get_payment(db, user.id, payment_id)
    data = payload.model_dump(exclude_unset=True)
    field_map = {
        "title": "title",
        "description": "description",
        "amount": "amount",
        "cycle": "cycle",
        "weeklyDays": "weekly_days",
        "dayOfMonth": "day_of_month",
        "monthOfYear": "month_of_year",
        "dueDate": "due_date",
        "status": "status",
        "enabled": "enabled",
        "lateFee": "late_fee",
        "lateFeeInterval": "late_fee_interval",
        "category": "category",
        "bucket": "bucket",
        "customPayDates": "custom_pay_dates",
        "autoCredit": "auto_credit",
    }
    for json_key, attr in field_map.items():
        if json_key in data:
            setattr(row, attr, data[json_key])
    db.commit()
    db.refresh(row)
    return payment_to_out(row)


@router.delete(
    "/payments/{payment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_payment(
    payment_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    row = _get_payment(db, user.id, payment_id)
    db.delete(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/salaries", response_model=schemas.SalaryProfileOut)
def create_salary(
    payload: schemas.SalaryProfileCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> schemas.SalaryProfileOut:
    sid = str(uuid.uuid4())
    gross_amount = payload.grossAmount if payload.grossAmount is not None else payload.netAmount
    row = SalaryProfile(
        id=sid,
        user_id=user.id,
        name=payload.name,
        gross_amount=gross_amount,
        net_amount=payload.netAmount,
        pay_cycle=payload.payCycle,
        pay_day=payload.payDay,
        custom_pay_dates=payload.customPayDates,
        last_pay_date=payload.lastPayDate,
        enabled=payload.enabled,
        auto_credit=payload.autoCredit,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return salary_to_out(row)


@router.patch("/salaries/{salary_id}", response_model=schemas.SalaryProfileOut)
def update_salary(
    salary_id: str,
    payload: schemas.SalaryProfileUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> schemas.SalaryProfileOut:
    row = _get_salary(db, user.id, salary_id)
    data = payload.model_dump(exclude_unset=True)
    field_map = {
        "name": "name",
        "grossAmount": "gross_amount",
        "netAmount": "net_amount",
        "payCycle": "pay_cycle",
        "payDay": "pay_day",
        "customPayDates": "custom_pay_dates",
        "lastPayDate": "last_pay_date",
        "enabled": "enabled",
        "autoCredit": "auto_credit",
    }
    for json_key, attr in field_map.items():
        if json_key in data:
            setattr(row, attr, data[json_key])
    db.commit()
    db.refresh(row)
    return salary_to_out(row)


@router.delete(
    "/salaries/{salary_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_salary(
    salary_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    row = _get_salary(db, user.id, salary_id)
    db.delete(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
