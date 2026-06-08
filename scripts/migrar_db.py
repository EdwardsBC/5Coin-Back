"""
Ejecuta migraciones de Alembic hasta la ultima revision (head).

Objetivo:
- Actualizar estructura/campos de la BD en local y produccion.
- Preservar datos existentes (usuarios y registros actuales).

Uso recomendado desde `back` con entorno activo:
    python scripts/migrar_db.py
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from dotenv import load_dotenv

BACK_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(BACK_ROOT / ".env")


def _require_alembic_files() -> tuple[Path, Path]:
    alembic_ini = BACK_ROOT / "alembic.ini"
    alembic_dir = BACK_ROOT / "alembic"

    if not alembic_ini.exists() or not alembic_dir.exists():
        raise FileNotFoundError(
            "No se encontro la configuracion de Alembic en back/. "
            "Asegurate de tener 'alembic.ini' y la carpeta 'alembic/' antes de ejecutar este script."
        )

    return alembic_ini, alembic_dir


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
    alembic_ini, _ = _require_alembic_files()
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
        raise SystemExit("No se pudo verificar el estado de Alembic después de migrar.")

    heads = _parse_revision_output(f"{heads_proc.stdout}\n{heads_proc.stderr}")
    current = _parse_revision_output(f"{current_proc.stdout}\n{current_proc.stderr}")

    if not heads:
        raise SystemExit("Alembic no reportó ninguna revisión head.")
    if current != heads:
        raise SystemExit(
            "La BD no quedó en la última revisión de Alembic. "
            f"current={sorted(current)} head={sorted(heads)}"
        )

    print(f"BD alineada con Alembic head: {', '.join(sorted(current))}")


def run_migration() -> None:
    # Ejecuta migraciones incrementales; no hace drop de tablas ni delete de filas.
    print("Aplicando migraciones con Alembic (upgrade head)...")
    result = _run_alembic(["upgrade", "head"])

    if result.returncode != 0:
        raise SystemExit(
            "Fallo la migracion con Alembic. Revisa la salida anterior y corrige la migracion antes de desplegar."
        )

    assert_database_at_head()
    print("Migracion completada correctamente. La estructura de la BD quedo actualizada sin borrar datos.")


if __name__ == "__main__":
    run_migration()
