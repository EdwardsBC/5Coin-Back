from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import schemas
from app.auth import get_current_user
from app.database import get_db
from app.models import User
from app.services import build_finance_state

router = APIRouter(prefix="/finance", tags=["finance"])


@router.get("/state", response_model=schemas.FinanceState)
def finance_state(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> schemas.FinanceState:
    return build_finance_state(db, user)
