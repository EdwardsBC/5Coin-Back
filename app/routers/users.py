from __future__ import annotations

from fastapi import APIRouter, Body, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app import schemas
from app.auth import get_current_user
from app.config import settings
from app.database import get_db
from app.alerts_preview_data import build_alerts_preview_snapshot
from app.email_templates import build_alerts_preview_email
from app.mail import send_smtp_email
from app.models import Budget, Goal, PlannedPayment, SalaryProfile, Transaction, User
from app.services import (
    _default_preferences_dict,
    apply_user_patch,
    merge_stored_preferences_for_user,
    user_to_profile,
)
from app.uploads import delete_local_upload, save_avatar_file

router = APIRouter(prefix="/users", tags=["users"])


@router.patch("/me", response_model=schemas.UserProfile)
def patch_me(
    body: schemas.UserPatchMe,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> schemas.UserProfile:
    try:
        apply_user_patch(user, body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.commit()
    db.refresh(user)
    return user_to_profile(user)


@router.post("/me/photo", response_model=schemas.UserProfile)
async def upload_my_photo(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> schemas.UserProfile:
    previous = user.photo_url
    relative_path = await save_avatar_file(user.id, file)
    user.photo_url = relative_path
    db.add(user)
    db.commit()
    db.refresh(user)
    if previous and previous != relative_path:
        delete_local_upload(previous)
    return user_to_profile(user)


@router.post("/me/alerts-test-email", response_model=schemas.MessageResponse)
def send_alerts_test_email(
    body: schemas.UserAlertsTestBody = Body(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> schemas.MessageResponse:
    if not settings.smtp_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="El envío de correo no está configurado (SMTP). Revisa las variables en .env",
        )
    snapshot = build_alerts_preview_snapshot(db, user, body)
    plain, html = build_alerts_preview_email(
        frontend_origin=settings.frontend_origin,
        user_name=(user.name or "").strip(),
        snapshot=snapshot,
        payment_days_before=body.paymentDaysBefore,
        salary_days_before=body.salaryDaysBefore,
        budget_threshold=body.budgetThreshold,
        ant_expense_alert=body.antExpenseAlert,
    )
    try:
        send_smtp_email(
            user.email,
            "Prueba de alertas — 5Coin",
            plain,
            html_body=html,
        )
    except Exception as exc:  # noqa: BLE001 — error SMTP útil para la app
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"No se pudo enviar el correo de prueba: {exc!s}",
        ) from exc
    return schemas.MessageResponse(
        message=f"Correo de prueba enviado a {user.email}. Revisa tu bandeja de entrada.",
    )


@router.post("/me/reset-data", response_model=schemas.MessageResponse)
def reset_my_data(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> schemas.MessageResponse:
    previous_photo = user.photo_url

    db.query(Transaction).filter(Transaction.user_id == user.id).delete(synchronize_session=False)
    db.query(Goal).filter(Goal.user_id == user.id).delete(synchronize_session=False)
    db.query(PlannedPayment).filter(PlannedPayment.user_id == user.id).delete(synchronize_session=False)
    db.query(SalaryProfile).filter(SalaryProfile.user_id == user.id).delete(synchronize_session=False)
    db.query(Budget).filter(Budget.user_id == user.id).delete(synchronize_session=False)

    preserved_preferences = merge_stored_preferences_for_user(user)
    preserved_rule = str(preserved_preferences.get("rule", "50/30/20"))
    preserved_distribution_locked = bool(preserved_preferences.get("distributionLocked", False))
    user.photo_url = None
    user.preferences = _default_preferences_dict(preserved_rule, preserved_distribution_locked)
    user.rule = user.preferences["rule"]
    db.add(user)
    db.commit()

    if previous_photo:
        delete_local_upload(previous_photo)

    return schemas.MessageResponse(message="Todos tus datos fueron reiniciados correctamente.")
