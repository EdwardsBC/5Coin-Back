from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import func, text
from sqlalchemy.orm import Session
import sqlalchemy as sa

from app import schemas
from app.auth import get_current_user
from app.backup_modules import build_module_workbook, import_module_workbook, list_backup_modules, resolve_module_id
from app.database import get_db
from app.models import BackupHistory, User
from app.routers.auth import _send_reset_email

router = APIRouter(prefix="/admin", tags=["admin"])

NORMAL_SIDEBAR_PATHS = {
    "/",
    "/transactions",
    "/salary",
    "/side-hustles",
    "/payments",
    "/expenses",
    "/savings-review",
    "/goals",
    "/savings",
    "/simulator",
}

SIDEBAR_PATH_ALIASES = {
    "/categories": "/savings",
}

TRACKABLE_SIDEBAR_PATHS = NORMAL_SIDEBAR_PATHS | set(SIDEBAR_PATH_ALIASES)

CANONICAL_SIDEBAR_LABELS = {
    "/": "Dashboard",
    "/transactions": "Movimientos",
    "/salary": "Sueldo",
    "/side-hustles": "Extras",
    "/payments": "Pagos",
    "/expenses": "Gastos",
    "/savings-review": "Chanchito",
    "/goals": "Metas",
    "/savings": "Categorías",
    "/simulator": "Simulador",
}


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _ensure_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Solo administradores")


def _user_country(user: User) -> str:
    prefs = user.preferences if isinstance(user.preferences, dict) else {}
    dc = prefs.get("displayCountry")
    return dc if isinstance(dc, str) and dc.strip() else "PE"


def _mask_email(email: str) -> str:
    parts = email.split("@")
    if len(parts) != 2:
        return email
    local, domain = parts
    if len(local) <= 2:
        masked_local = local[0] + "*" if local else "*"
    else:
        masked_local = local[:2] + "*" * (len(local) - 2)
    return f"{masked_local}@{domain}"


def _normalize_sidebar_path(path: str) -> str:
    return SIDEBAR_PATH_ALIASES.get(path, path)


def _normalize_sidebar_label(path: str, label: str) -> str:
    normalized_path = _normalize_sidebar_path(path)
    return CANONICAL_SIDEBAR_LABELS.get(normalized_path, label.strip() or normalized_path)


def _sidebar_metric_columns(db: Session) -> set[str]:
    inspector = sa.inspect(db.get_bind())
    tables = set(inspector.get_table_names())
    if "tc_sidebar_metric" not in tables:
        return set()
    return {str(col["name"]) for col in inspector.get_columns("tc_sidebar_metric")}


def _load_sidebar_usage(
    db: Session,
    *,
    period_year: int,
    period_month: int,
) -> tuple[list[schemas.AdminSidebarMetricOut], set[int]]:
    metric_columns = _sidebar_metric_columns(db)
    if not metric_columns:
        return [], set()

    has_period_columns = {"int_period_year", "int_period_month"}.issubset(metric_columns)
    usage_by_path: dict[str, dict[str, int | str]] = {}
    metric_years: set[int] = set()

    if has_period_columns:
        usage_rows = db.execute(
            text(
                """
                SELECT str_path, str_label, int_visits
                FROM tc_sidebar_metric
                WHERE int_period_year = :year
                  AND int_period_month = :month
                ORDER BY int_visits DESC, str_path ASC
                """
            ),
            {"year": period_year, "month": period_month},
        ).mappings()
        year_rows = db.execute(
            text(
                """
                SELECT DISTINCT int_period_year
                FROM tc_sidebar_metric
                WHERE int_period_year IS NOT NULL
                """
            )
        ).all()
        metric_years = {
            int(row[0]) for row in year_rows if row and row[0] is not None
        }
    else:
        usage_rows = db.execute(
            text(
                """
                SELECT str_path, str_label, int_visits
                FROM tc_sidebar_metric
                ORDER BY int_visits DESC, str_path ASC
                """
            )
        ).mappings()

    for row in usage_rows:
        raw_path = str(row["str_path"])
        if raw_path not in TRACKABLE_SIDEBAR_PATHS:
            continue
        normalized_path = _normalize_sidebar_path(raw_path)
        entry = usage_by_path.setdefault(
            normalized_path,
            {
                "path": normalized_path,
                "label": _normalize_sidebar_label(raw_path, str(row["str_label"] or normalized_path)),
                "visits": 0,
            },
        )
        entry["visits"] = int(entry["visits"]) + int(row["int_visits"] or 0)

    usage = [
        schemas.AdminSidebarMetricOut(
            path=str(row["path"]),
            label=str(row["label"]),
            visits=int(row["visits"]),
        )
        for row in sorted(usage_by_path.values(), key=lambda item: (-int(item["visits"]), str(item["label"])))
    ]
    return usage, metric_years


def _is_banned(user: User) -> bool:
    if bool(user.ban_permanent):
        return True
    if user.ban_until is None:
        return False
    dt = user.ban_until if user.ban_until.tzinfo is not None else user.ban_until.replace(tzinfo=UTC)
    return dt > _utcnow()


def _log_backup_event(
    db: Session,
    *,
    action: str,
    filename: str,
    status: str,
    detail: str | None = None,
) -> None:
    row = BackupHistory(
        action=action,
        filename=filename,
        status=status,
        detail=detail,
        created_at=_utcnow(),
    )
    db.add(row)
    db.commit()


@router.get("/backups/modules", response_model=list[schemas.AdminBackupModuleOut])
def list_backup_module_defs(
    current: User = Depends(get_current_user),
) -> list[schemas.AdminBackupModuleOut]:
    _ensure_admin(current)
    return [
        schemas.AdminBackupModuleOut(id=m.id, label=m.label, description=m.description)
        for m in list_backup_modules()
    ]


@router.get("/dashboard", response_model=schemas.AdminDashboardOut)
def admin_dashboard(
    month: int | None = Query(default=None, ge=1, le=12),
    year: int | None = Query(default=None, ge=2024, le=2100),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> schemas.AdminDashboardOut:
    _ensure_admin(current)
    now = _utcnow()
    period_month = month or now.month
    period_year = year or now.year
    total_users = int(db.query(func.count(User.id)).scalar() or 0)
    verified_users = int(db.query(func.count(User.id)).filter(User.email_verified.is_(True)).scalar() or 0)

    usage, metric_years = _load_sidebar_usage(db, period_year=period_year, period_month=period_month)

    users = db.query(User).all()
    by_country: dict[str, int] = {}
    available_years = {period_year, now.year}
    for u in users:
        if u.last_login_at:
            login_dt = u.last_login_at if u.last_login_at.tzinfo is not None else u.last_login_at.replace(tzinfo=UTC)
            available_years.add(login_dt.year)
            if login_dt.year == period_year and login_dt.month == period_month:
                c = _user_country(u)
                by_country[c] = by_country.get(c, 0) + 1

    available_years.update(metric_years)

    countries = [
        schemas.AdminCountryCountOut(country=country, total=total)
        for country, total in sorted(by_country.items(), key=lambda x: (-x[1], x[0]))
    ]
    return schemas.AdminDashboardOut(
        totalUsers=total_users,
        verifiedUsers=verified_users,
        sidebarUsage=usage,
        usersByCountry=countries,
        availableYears=sorted(available_years, reverse=True),
    )


@router.get("/users", response_model=list[schemas.AdminUserOut])
def admin_list_users(
    show_emails: bool = False,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[schemas.AdminUserOut]:
    _ensure_admin(current)
    rows = db.query(User).order_by(User.id.asc()).all()
    out: list[schemas.AdminUserOut] = []
    for row in rows:
        out.append(
            schemas.AdminUserOut(
                id=row.id,
                name=row.name,
                email=row.email if show_emails else _mask_email(row.email),
                emailVerified=bool(row.email_verified),
                role=row.role if row.role in ("admin", "user", "premium") else "user",
                isBanned=_is_banned(row),
                banPermanent=bool(row.ban_permanent),
                banUntil=row.ban_until.isoformat() if row.ban_until else None,
                lastLoginAt=row.last_login_at.isoformat() if row.last_login_at else None,
                country=_user_country(row),
            )
        )
    return out


@router.patch("/users/{user_id}/role", response_model=schemas.AdminUserOut)
def admin_set_role(
    user_id: int,
    body: schemas.AdminUpdateRoleBody,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> schemas.AdminUserOut:
    _ensure_admin(current)
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    user.role = body.role
    db.add(user)
    db.commit()
    db.refresh(user)
    return schemas.AdminUserOut(
        id=user.id,
        name=user.name,
        email=_mask_email(user.email),
        emailVerified=bool(user.email_verified),
        role=user.role if user.role in ("admin", "user", "premium") else "user",
        isBanned=_is_banned(user),
        banPermanent=bool(user.ban_permanent),
        banUntil=user.ban_until.isoformat() if user.ban_until else None,
        lastLoginAt=user.last_login_at.isoformat() if user.last_login_at else None,
        country=_user_country(user),
    )


@router.patch("/users/{user_id}/ban", response_model=schemas.MessageResponse)
def admin_ban_user(
    user_id: int,
    body: schemas.AdminBanBody,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> schemas.MessageResponse:
    _ensure_admin(current)
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    if body.permanent:
        user.ban_permanent = True
        user.ban_until = None
        msg = "Usuario bloqueado permanentemente"
    else:
        if body.minutes is None:
            user.ban_permanent = False
            user.ban_until = None
            msg = "Bloqueo retirado"
        else:
            user.ban_permanent = False
            user.ban_until = _utcnow() + timedelta(minutes=body.minutes)
            msg = f"Usuario bloqueado por {body.minutes} minutos"
    db.add(user)
    db.commit()
    return schemas.MessageResponse(message=msg)


@router.post("/users/{user_id}/send-reset", response_model=schemas.MessageResponse)
def admin_send_reset_mail(
    user_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> schemas.MessageResponse:
    _ensure_admin(current)
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    token = f"admin-reset-{user.id}-{int(_utcnow().timestamp())}"
    user.password_reset_token = token
    user.password_reset_expires = _utcnow() + timedelta(hours=2)
    db.add(user)
    db.commit()
    _send_reset_email(user.email, token)
    return schemas.MessageResponse(message=f"Correo de restablecimiento enviado a {user.email}")


@router.post("/track-sidebar", response_model=schemas.MessageResponse)
def track_sidebar(
    body: schemas.AdminSidebarTrackBody,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> schemas.MessageResponse:
    # Cualquier usuario autenticado suma métricas globales.
    _ = current
    if body.path not in TRACKABLE_SIDEBAR_PATHS:
        return schemas.MessageResponse(message="ignored")
    now = _utcnow()
    normalized_path = _normalize_sidebar_path(body.path)
    normalized_label = _normalize_sidebar_label(body.path, body.label)
    metric_columns = _sidebar_metric_columns(db)
    has_period_columns = {"int_period_year", "int_period_month"}.issubset(metric_columns)

    if has_period_columns:
        row = db.execute(
            text(
                """
                SELECT int_id, int_visits
                FROM tc_sidebar_metric
                WHERE str_path = :path
                  AND int_period_year = :year
                  AND int_period_month = :month
                LIMIT 1
                """
            ),
            {"path": normalized_path, "year": now.year, "month": now.month},
        ).mappings().first()
        if row is None:
            db.execute(
                text(
                    """
                    INSERT INTO tc_sidebar_metric (str_path, str_label, int_period_year, int_period_month, int_visits)
                    VALUES (:path, :label, :year, :month, 1)
                    """
                ),
                {"path": normalized_path, "label": normalized_label, "year": now.year, "month": now.month},
            )
        else:
            db.execute(
                text(
                    """
                    UPDATE tc_sidebar_metric
                    SET str_label = :label,
                        int_visits = :visits
                    WHERE int_id = :id
                    """
                ),
                {"id": int(row["int_id"]), "label": normalized_label, "visits": int(row["int_visits"] or 0) + 1},
            )
    else:
        row = db.execute(
            text(
                """
                SELECT int_id, int_visits
                FROM tc_sidebar_metric
                WHERE str_path = :path
                LIMIT 1
                """
            ),
            {"path": normalized_path},
        ).mappings().first()
        if row is None:
            db.execute(
                text(
                    """
                    INSERT INTO tc_sidebar_metric (str_path, str_label, int_visits)
                    VALUES (:path, :label, 1)
                    """
                ),
                {"path": normalized_path, "label": normalized_label},
            )
        else:
            db.execute(
                text(
                    """
                    UPDATE tc_sidebar_metric
                    SET str_label = :label,
                        int_visits = :visits
                    WHERE int_id = :id
                    """
                ),
                {"id": int(row["int_id"]), "label": normalized_label, "visits": int(row["int_visits"] or 0) + 1},
            )
    db.commit()
    return schemas.MessageResponse(message="ok")


@router.get("/backups/history", response_model=list[schemas.AdminBackupHistoryOut])
def list_backup_history(
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[schemas.AdminBackupHistoryOut]:
    _ensure_admin(current)
    rows = db.query(BackupHistory).order_by(BackupHistory.created_at.desc(), BackupHistory.id.desc()).all()
    out: list[schemas.AdminBackupHistoryOut] = []
    for row in rows:
        action = row.action if row.action in ("export", "import") else "export"
        st = row.status if row.status in ("success", "failed") else "failed"
        out.append(
            schemas.AdminBackupHistoryOut(
                id=row.id,
                action=action,  # type: ignore[arg-type]
                filename=row.filename,
                status=st,  # type: ignore[arg-type]
                detail=row.detail,
                createdAt=row.created_at.isoformat(),
            )
        )
    return out


@router.get("/backups/export-excel")
def export_backup_excel(
    module: str | None = Query(default="full", description="Módulo: full, movimientos, sueldo, etc."),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    _ensure_admin(current)
    try:
        module_id = resolve_module_id(module)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        buf, filename = build_module_workbook(db, module_id)
        _log_backup_event(
            db,
            action="export",
            filename=filename,
            status="success",
            detail=f"module={module_id}",
        )
        return StreamingResponse(
            buf,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        _log_backup_event(
            db,
            action="export",
            filename=f"backup_{module_id}_failed.xlsx",
            status="failed",
            detail=f"module={module_id}; {exc}",
        )
        raise HTTPException(status_code=500, detail=f"No se pudo exportar backup Excel: {exc!s}") from exc


@router.post("/backups/import-excel", response_model=schemas.MessageResponse)
async def import_backup_excel(
    file: UploadFile = File(...),
    module: str | None = Query(default="full", description="Módulo: full, movimientos, sueldo, etc."),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> schemas.MessageResponse:
    _ensure_admin(current)
    try:
        module_id = resolve_module_id(module)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    raw_name = (file.filename or "").strip()
    filename = raw_name or f"backup_{module_id}_{_utcnow().strftime('%Y-%m-%d_%H-%M-%S')}.xlsx"
    if not filename.lower().endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="Solo se aceptan archivos .xlsx")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Archivo vacío")

    bind = db.get_bind()
    try:
        import_module_workbook(db, content, module_id)
        db.commit()
        label = _backup_module_label(module_id)
        _log_backup_event(
            db,
            action="import",
            filename=filename,
            status="success",
            detail=f"module={module_id}",
        )
        return schemas.MessageResponse(message=f"Importación de {label} completada correctamente.")
    except ValueError as exc:
        db.rollback()
        _log_backup_event(db, action="import", filename=filename, status="failed", detail=str(exc))
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except HTTPException:
        db.rollback()
        try:
            if bind.dialect.name == "mysql":
                db.execute(text("SET FOREIGN_KEY_CHECKS=1"))
                db.commit()
        except Exception:
            db.rollback()
        _log_backup_event(db, action="import", filename=filename, status="failed", detail="Formato inválido")
        raise
    except Exception as exc:
        db.rollback()
        try:
            if bind.dialect.name == "mysql":
                db.execute(text("SET FOREIGN_KEY_CHECKS=1"))
                db.commit()
        except Exception:
            db.rollback()
        _log_backup_event(db, action="import", filename=filename, status="failed", detail=str(exc))
        raise HTTPException(status_code=500, detail=f"No se pudo importar backup Excel: {exc!s}") from exc


def _backup_module_label(module_id: str) -> str:
    for m in list_backup_modules():
        if m.id == module_id:
            return m.label
    return module_id
