from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app import schemas
from app.auth import get_current_user
from app.bcp_parser import parse_bcp_statement_pdf
from app.database import get_db
from app.models import Transaction, User
from app.reconcile import reconcile_by_amount

router = APIRouter(prefix="/statements", tags=["statements"])

SUPPORTED_BANKS = frozenset({"bcp"})


@router.post("/reconcile", response_model=schemas.StatementReconcileOut)
async def reconcile_bank_statement(
    file: UploadFile = File(...),
    bank: str = Form(...),
    year: int = Form(...),
    month: int = Form(..., ge=1, le=12),
    password: str | None = Form(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> schemas.StatementReconcileOut:
    bank_id = bank.strip().lower()
    if bank_id not in SUPPORTED_BANKS:
        raise HTTPException(status_code=400, detail="Banco no soportado. Por ahora solo BCP.")

    raw_name = (file.filename or "").strip().lower()
    if not raw_name.endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Solo se aceptan archivos PDF.")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Archivo vacío.")

    try:
        statement_rows = parse_bcp_statement_pdf(
            content,
            password=password,
            year=year,
            month=month,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    txs = (
        db.query(Transaction)
        .filter(Transaction.user_id == user.id)
        .order_by(Transaction.date.asc())
        .all()
    )
    result = reconcile_by_amount(txs, statement_rows, year=year, month=month)

    def system_out(row) -> schemas.StatementReconcileTxOut:
        return schemas.StatementReconcileTxOut(
            id=row.id,
            date=row.date,
            description=row.description,
            amount=row.amount,
            kind=row.kind,  # type: ignore[arg-type]
            category=getattr(row, "category", None),
        )

    def stmt_out(row: dict) -> schemas.StatementReconcileTxOut:
        return schemas.StatementReconcileTxOut(
            id=row["id"],
            date=row["date"],
            description=row["description"],
            amount=row["amount"],
            kind=row["kind"],  # type: ignore[arg-type]
            category=None,
        )

    prefix = f"{year:04d}-{month:02d}"
    system_month = [t for t in txs if t.type != "transfer" and t.date.startswith(prefix)]

    return schemas.StatementReconcileOut(
        bank=bank_id,
        year=year,
        month=month,
        statementCount=len(statement_rows),
        systemCount=len(system_month),
        matches=[
            schemas.StatementReconcileMatchOut(
                id=m.id,
                amount=m.amount,
                system=system_out(m.system),
                statement=stmt_out(m.statement),
            )
            for m in result.matches
        ],
        systemOnly=[system_out(r) for r in result.system_only],
        statementOnly=[stmt_out(r) for r in result.statement_only],
    )
