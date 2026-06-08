"""
Resetea por completo la base de datos, aplica migraciones Alembic y crea el usuario admin.

DESTRUCTIVO: elimina todos los datos de la BD configurada en back/.env.

Pasos:
1. DROP DATABASE + CREATE DATABASE (MySQL)
2. alembic upgrade head
3. Crear usuario administrador inicial

Uso recomendado desde `back` con entorno activo:
    python scripts/reset_db.py
    python scripts/reset_db.py --yes
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

BACK_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACK_ROOT))
load_dotenv(BACK_ROOT / ".env")

from app.auth import hash_password  # noqa: E402
from app.config import settings  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models import Budget, User  # noqa: E402
from app.services import default_budget_categories  # noqa: E402

ADMIN_EMAIL = "m4px_bc@hotmail.com"
ADMIN_NAME = "Edwards Barboza"
ADMIN_PASSWORD = "Edwards023*"


def _require_alembic_files() -> Path:
    alembic_ini = BACK_ROOT / "alembic.ini"
    alembic_dir = BACK_ROOT / "alembic"

    if not alembic_ini.exists() or not alembic_dir.exists():
        raise FileNotFoundError(
            "No se encontró la configuración de Alembic en back/. "
            "Asegúrate de tener 'alembic.ini' y la carpeta 'alembic/'."
        )

    return alembic_ini


def _parse_revision_output(output: str) -> set[str]:
    revisions: set[str] = set()
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("INFO"):
            continue
        token = line.split()[0].strip()
        if token and token.lower() != "none":
            revisions.add(token)
    return revisions


def _run_alembic(args: list[str], *, capture_output: bool = False) -> subprocess.CompletedProcess[str]:
    alembic_ini = _require_alembic_files()
    env = os.environ.copy()
    command = [sys.executable, "-m", "alembic", "-c", str(alembic_ini), *args]
    return subprocess.run(
        command,
        cwd=str(BACK_ROOT),
        env=env,
        check=False,
        text=True,
        capture_output=capture_output,
    )


def assert_database_at_head() -> None:
    heads_proc = _run_alembic(["heads"], capture_output=True)
    current_proc = _run_alembic(["current"], capture_output=True)
    if heads_proc.returncode != 0 or current_proc.returncode != 0:
        raise SystemExit("No se pudo verificar el estado de Alembic después del reset.")

    heads = _parse_revision_output(f"{heads_proc.stdout}\n{heads_proc.stderr}")
    current = _parse_revision_output(f"{current_proc.stdout}\n{current_proc.stderr}")

    if not heads:
        raise SystemExit("Alembic no reportó ninguna revisión head.")
    if current != heads:
        raise SystemExit(
            "La BD reseteada no quedó en la última revisión de Alembic. "
            f"current={sorted(current)} head={sorted(heads)}"
        )

    print(f"BD alineada con Alembic head: {', '.join(sorted(current))}")


def _server_database_url() -> str:
    password = settings.mysql_password.replace("@", "%40")
    return (
        f"mysql+pymysql://{settings.mysql_user}:{password}"
        f"@{settings.mysql_host}:{settings.mysql_port}/"
    )


def confirm_reset(database_name: str, skip_confirm: bool) -> None:
    if skip_confirm:
        return

    print(f"\nADVERTENCIA: se borrará por completo la base de datos '{database_name}'.")
    print("Todos los usuarios, transacciones y configuraciones se perderán.\n")
    typed = input(f"Escribe '{database_name}' para continuar: ").strip()
    if typed != database_name:
        raise SystemExit("Operación cancelada.")


def drop_and_recreate_database() -> None:
    db_name = settings.mysql_database
    engine = create_engine(_server_database_url(), pool_pre_ping=True)

    print(f"Eliminando y recreando la base de datos '{db_name}'...")
    with engine.begin() as conn:
        conn.execute(text(f"DROP DATABASE IF EXISTS `{db_name}`"))
        conn.execute(
            text(
                f"CREATE DATABASE `{db_name}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
        )
    engine.dispose()
    print(f"Base de datos '{db_name}' recreada vacía.")


def run_alembic_migrations() -> None:
    print("Aplicando migraciones con Alembic (upgrade head)...")
    result = _run_alembic(["upgrade", "head"])
    if result.returncode != 0:
        raise SystemExit(
            "Falló la migración con Alembic. Revisa la salida anterior antes de continuar."
        )
    assert_database_at_head()
    print("Migraciones aplicadas correctamente.")


def create_admin_user() -> None:
    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.email == ADMIN_EMAIL).first()
        if existing:
            existing.name = ADMIN_NAME
            existing.hashed_password = hash_password(ADMIN_PASSWORD)
            existing.role = "admin"
            existing.email_verified = True
            existing.verification_token = None
            existing.verification_token_expires = None
            db.add(existing)
            db.commit()
            print(f"Usuario admin actualizado: {ADMIN_EMAIL}")
            return

        user = User(
            email=ADMIN_EMAIL,
            hashed_password=hash_password(ADMIN_PASSWORD),
            name=ADMIN_NAME,
            rule="50/30/20",
            email_verified=True,
            role="admin",
        )
        db.add(user)
        db.flush()
        db.add(
            Budget(
                user_id=user.id,
                monthly_income=0,
                categories=default_budget_categories(),
            )
        )
        db.commit()
        print(f"Usuario admin creado: {ADMIN_EMAIL} ({ADMIN_NAME})")
    finally:
        db.close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Resetea la BD, migra con Alembic y crea admin.")
    parser.add_argument(
        "--yes",
        "-y",
        action="store_true",
        help="Omitir confirmación interactiva.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    confirm_reset(settings.mysql_database, skip_confirm=args.yes)

    drop_and_recreate_database()
    run_alembic_migrations()
    create_admin_user()

    print("\nReset completado.")
    print(f"  BD: {settings.mysql_database} @ {settings.mysql_host}:{settings.mysql_port}")
    print(f"  Admin: {ADMIN_EMAIL}")


if __name__ == "__main__":
    main()
