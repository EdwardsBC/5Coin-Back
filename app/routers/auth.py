from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app import schemas
from app.auth import create_access_token, get_current_user, hash_password, verify_password
from app.config import settings
from app.database import get_db
from app.email_templates import build_password_reset_email, build_verification_email
from app.mail import send_smtp_email
from app.models import Budget, Goal, Transaction, User
from app.services import _default_preferences_dict, default_budget_categories, user_to_profile

router = APIRouter(prefix="/auth", tags=["auth"])

VERIFY_HOURS = 48
RESET_HOURS = 2


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _expires_at(hours: int) -> datetime:
    return _utcnow() + timedelta(hours=hours)


def _naive_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _is_user_banned(user: User) -> bool:
    if bool(user.ban_permanent):
        return True
    exp = _naive_utc(user.ban_until)
    return bool(exp is not None and exp > _utcnow())


def _send_verification_email(to_email: str, token: str) -> None:
    plain, html = build_verification_email(
        frontend_origin=settings.frontend_origin,
        token=token,
        validity_hours=VERIFY_HOURS,
    )
    send_smtp_email(to_email, "Verifica tu correo — 5Coin", plain, html_body=html)


def _send_reset_email(to_email: str, token: str) -> None:
    plain, html = build_password_reset_email(
        frontend_origin=settings.frontend_origin,
        token=token,
        validity_hours=RESET_HOURS,
    )
    send_smtp_email(to_email, "Restablecer contraseña — 5Coin", plain, html_body=html)


@router.post("/register", response_model=schemas.RegisterResponse)
def register(payload: schemas.UserCreate, db: Session = Depends(get_db)) -> schemas.RegisterResponse:
    if not settings.smtp_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="El envío de correo no está configurado (SMTP). Revisa las variables en .env",
        )
    if db.query(User).filter(User.email == str(payload.email)).first():
        raise HTTPException(status_code=400, detail="El correo ya está registrado")

    raw_token = secrets.token_urlsafe(32)
    user = User(
        email=str(payload.email),
        hashed_password=hash_password(payload.password),
        name=payload.name or "Usuario",
        rule=payload.rule,
        preferences=_default_preferences_dict(payload.rule, distribution_locked=True),
        email_verified=False,
        verification_token=raw_token,
        verification_token_expires=_expires_at(VERIFY_HOURS),
    )
    db.add(user)
    db.flush()
    cats = default_budget_categories()
    db.add(
        Budget(
            user_id=user.id,
            monthly_income=0,
            categories=cats,
        )
    )
    try:
        _send_verification_email(user.email, raw_token)
    except Exception as exc:  # noqa: BLE001 — mostrar error SMTP al cliente
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"No se pudo enviar el correo de verificación: {exc!s}",
        ) from exc
    db.commit()
    return schemas.RegisterResponse(
        message="Te hemos enviado un correo con un enlace para verificar tu cuenta.",
        email=user.email,
    )


@router.post("/verify-email", response_model=schemas.Token)
def verify_email(payload: schemas.TokenBody, db: Session = Depends(get_db)) -> schemas.Token:
    user = db.query(User).filter(User.verification_token == payload.token).first()
    if user is None:
        raise HTTPException(status_code=400, detail="Enlace inválido o ya utilizado")
    exp = _naive_utc(user.verification_token_expires)
    if exp is None or exp < _utcnow():
        raise HTTPException(status_code=400, detail="El enlace de verificación ha caducado")
    user.email_verified = True
    user.verification_token = None
    user.verification_token_expires = None
    user.last_login_at = _utcnow()
    db.add(user)
    db.commit()
    token = create_access_token(user.email)
    return schemas.Token(access_token=token)


@router.post("/resend-verification", response_model=schemas.MessageResponse)
def resend_verification(
    payload: schemas.ResendVerificationBody, db: Session = Depends(get_db)
) -> schemas.MessageResponse:
    if not settings.smtp_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="El envío de correo no está configurado (SMTP).",
        )
    user = db.query(User).filter(User.email == str(payload.email)).first()
    if user is None or user.email_verified:
        return schemas.MessageResponse(
            message="Si el correo existe y no está verificado, recibirás un nuevo enlace.",
        )
    raw_token = secrets.token_urlsafe(32)
    user.verification_token = raw_token
    user.verification_token_expires = _expires_at(VERIFY_HOURS)
    try:
        _send_verification_email(user.email, raw_token)
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"No se pudo enviar el correo: {exc!s}",
        ) from exc
    db.commit()
    return schemas.MessageResponse(
        message="Si el correo existe y no está verificado, recibirás un nuevo enlace.",
    )


@router.post("/login", response_model=schemas.Token)
def login(payload: schemas.UserLogin, db: Session = Depends(get_db)) -> schemas.Token:
    user = db.query(User).filter(User.email == str(payload.email)).first()
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Credenciales incorrectas")
    if not user.email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Debes verificar tu correo antes de iniciar sesión. Revisa tu bandeja de entrada.",
        )
    if _is_user_banned(user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tu cuenta está temporalmente restringida. Contacta con soporte.",
        )
    user.last_login_at = _utcnow()
    db.add(user)
    db.commit()
    token = create_access_token(user.email)
    return schemas.Token(access_token=token)


@router.post("/forgot-password", response_model=schemas.MessageResponse)
def forgot_password(
    payload: schemas.ForgotPasswordBody, db: Session = Depends(get_db)
) -> schemas.MessageResponse:
    msg = schemas.MessageResponse(
        message="Si el correo está registrado, recibirás instrucciones para restablecer la contraseña.",
    )
    if not settings.smtp_configured:
        return msg
    user = db.query(User).filter(User.email == str(payload.email)).first()
    if user is None or not user.email_verified:
        return msg
    raw_token = secrets.token_urlsafe(32)
    try:
        _send_reset_email(user.email, raw_token)
    except Exception:
        return msg
    user.password_reset_token = raw_token
    user.password_reset_expires = _expires_at(RESET_HOURS)
    db.commit()
    return msg


@router.post("/reset-password", response_model=schemas.MessageResponse)
def reset_password(payload: schemas.ResetPasswordBody, db: Session = Depends(get_db)) -> schemas.MessageResponse:
    user = db.query(User).filter(User.password_reset_token == payload.token).first()
    if user is None:
        raise HTTPException(status_code=400, detail="Enlace inválido o ya utilizado")
    exp = _naive_utc(user.password_reset_expires)
    if exp is None or exp < _utcnow():
        raise HTTPException(status_code=400, detail="El enlace ha caducado. Solicita uno nuevo.")
    user.hashed_password = hash_password(payload.password)
    user.password_reset_token = None
    user.password_reset_expires = None
    db.commit()
    return schemas.MessageResponse(message="Contraseña actualizada. Ya puedes iniciar sesión.")


@router.get("/me", response_model=schemas.UserProfile)
def me(current: User = Depends(get_current_user)) -> schemas.UserProfile:
    return user_to_profile(current)
