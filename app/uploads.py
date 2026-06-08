from __future__ import annotations

import secrets
from pathlib import Path

from fastapi import HTTPException, UploadFile, status

from app.config import settings

BACK_ROOT = Path(__file__).resolve().parent.parent
UPLOADS_ROOT = BACK_ROOT / "uploads"
AVATARS_DIR = UPLOADS_ROOT / "avatars"

ALLOWED_IMAGE_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
}
MAX_AVATAR_BYTES = 5 * 1024 * 1024


def ensure_upload_dirs() -> None:
    AVATARS_DIR.mkdir(parents=True, exist_ok=True)


def is_local_upload(path: str | None) -> bool:
    return bool(path and path.strip().startswith("/uploads/"))


def local_path_from_relative(relative: str) -> Path:
    clean = relative.strip().lstrip("/")
    return BACK_ROOT / clean


def public_photo_url(stored: str | None) -> str | None:
    if not stored or not stored.strip():
        return None
    value = stored.strip()
    if value.startswith("http://") or value.startswith("https://"):
        return value
    if is_local_upload(value):
        return value
    base = settings.api_public_url.rstrip("/")
    if value.startswith("/"):
        return f"{base}{value}"
    return f"{base}/{value}"


def delete_local_upload(relative: str | None) -> None:
    if not is_local_upload(relative):
        return
    try:
        fp = local_path_from_relative(relative or "")
        if fp.is_file():
            fp.unlink()
    except OSError:
        pass


async def save_avatar_file(user_id: int, file: UploadFile) -> str:
    content_type = (file.content_type or "").split(";")[0].strip().lower()
    ext = ALLOWED_IMAGE_TYPES.get(content_type)
    if ext is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Formato no permitido. Usa JPG, PNG, WEBP o GIF.",
        )

    data = await file.read()
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Archivo vacío.")
    if len(data) > MAX_AVATAR_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La imagen no puede superar 5 MB.",
        )

    ensure_upload_dirs()
    filename = f"user_{user_id}_{secrets.token_hex(8)}{ext}"
    dest = AVATARS_DIR / filename
    dest.write_bytes(data)
    return f"/uploads/avatars/{filename}"
