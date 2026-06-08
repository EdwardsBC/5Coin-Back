from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import schemas
from app.auth import get_current_user
from app.database import get_db
from app.models import Goal, Transaction, User
from app.services import goal_to_out

router = APIRouter(prefix="/goals", tags=["goals"])


@router.get("", response_model=list[schemas.GoalOut])
def list_goals(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[schemas.GoalOut]:
    rows = db.query(Goal).filter(Goal.user_id == user.id).all()
    return [goal_to_out(g) for g in rows]


@router.post("", response_model=schemas.GoalOut)
def create_goal(
    payload: schemas.GoalCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> schemas.GoalOut:
    row = Goal(
        id=str(uuid.uuid4()),
        user_id=user.id,
        title=payload.title,
        target=payload.target,
        current=payload.current,
        deadline=payload.deadline or "",
        category=payload.category,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return goal_to_out(row)


@router.patch("/{goal_id}", response_model=schemas.GoalOut)
def patch_goal(
    goal_id: str,
    payload: schemas.GoalUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> schemas.GoalOut:
    row = db.query(Goal).filter(Goal.id == goal_id, Goal.user_id == user.id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Meta no encontrada")
    data = payload.model_dump(exclude_unset=True)
    if not data:
        raise HTTPException(status_code=400, detail="No hay campos para actualizar")
    if "title" in data:
        row.title = data["title"]
    if "target" in data:
        row.target = data["target"]
    if "deadline" in data:
        row.deadline = data["deadline"] or ""
    if "category" in data:
        row.category = data["category"]
    db.commit()
    db.refresh(row)
    return goal_to_out(row)


@router.delete("/{goal_id}", status_code=204, response_model=None)
def delete_goal(
    goal_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> None:
    row = db.query(Goal).filter(Goal.id == goal_id, Goal.user_id == user.id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Meta no encontrada")
    db.delete(row)
    db.commit()


@router.patch("/{goal_id}/contribute", response_model=schemas.GoalOut)
def contribute_goal(
    goal_id: str,
    body: schemas.GoalContribute,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> schemas.GoalOut:
    row = db.query(Goal).filter(Goal.id == goal_id, Goal.user_id == user.id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Meta no encontrada")
    row.current = float(row.current) + body.amount
    db.commit()
    db.refresh(row)
    return goal_to_out(row)


@router.patch("/{goal_id}/withdraw", response_model=schemas.GoalOut)
def withdraw_goal(
    goal_id: str,
    body: schemas.GoalWithdraw,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> schemas.GoalOut:
    row = db.query(Goal).filter(Goal.id == goal_id, Goal.user_id == user.id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Meta no encontrada")
    if float(row.current) < body.amount:
        raise HTTPException(status_code=400, detail="Fondos insuficientes en la meta")

    row.current = float(row.current) - body.amount
    tx = Transaction(
        id=str(uuid.uuid4()),
        user_id=user.id,
        type="income",
        category="Retiro de meta",
        amount=body.amount,
        date=date.today().isoformat(),
        description=f"Retiro desde meta: {row.title}",
        is_fixed=False,
        is_ant=False,
        status="paid",
        bucket=body.toBucket,
        to_bucket=None,
    )
    db.add(tx)
    db.commit()
    db.refresh(row)
    return goal_to_out(row)
