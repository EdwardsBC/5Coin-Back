"""Definición y lógica de backups por sección de la app."""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from io import BytesIO
from typing import Callable

from openpyxl import Workbook, load_workbook
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import Base
from app.models import User
from app.services import merge_stored_preferences_for_user

CHANCHITO_PREFS_SHEET = "chanchito_savings_prefs"
BACKUP_META_SHEET = "_backup_meta"
BACKUP_SCHEMA_VERSION = "2026-05-25"

TransactionFilter = Callable[[dict], bool] | None


@dataclass(frozen=True)
class BackupModuleDef:
    id: str
    label: str
    description: str
    tables: tuple[str, ...]
    transaction_filter: TransactionFilter = None
    include_chanchito_prefs: bool = False


def _is_salary_like_row(row: dict) -> bool:
    if str(row.get("str_type") or "") != "income":
        return False
    cat = str(row.get("str_category") or "")
    desc = str(row.get("str_description") or "").lower()
    if cat == "Sueldo":
        return True
    if "cobro efectuado" in desc:
        return True
    if desc == "sueldo" or "nómina" in desc or "nomina" in desc:
        return True
    return False


def _extras_row(row: dict) -> bool:
    return str(row.get("str_type") or "") == "income" and not _is_salary_like_row(row)


def _gastos_row(row: dict) -> bool:
    return str(row.get("str_type") or "") == "expense"


def _control_row(row: dict) -> bool:
    return str(row.get("str_type") or "") == "transfer"


BACKUP_MODULES: dict[str, BackupModuleDef] = {
    "full": BackupModuleDef(
        id="full",
        label="Completo",
        description="Todas las tablas de la base de datos.",
        tables=(),  # se resuelve en runtime con inspector
    ),
    "movimientos": BackupModuleDef(
        id="movimientos",
        label="Movimientos",
        description="Todos los movimientos (tr_transaction).",
        tables=("tr_transaction",),
    ),
    "sueldo": BackupModuleDef(
        id="sueldo",
        label="Sueldo",
        description="Perfiles de sueldo (tc_salary_profile).",
        tables=("tc_salary_profile",),
    ),
    "extras": BackupModuleDef(
        id="extras",
        label="Extras",
        description="Ingresos extra (income que no son sueldo).",
        tables=("tr_transaction",),
        transaction_filter=_extras_row,
    ),
    "pagos": BackupModuleDef(
        id="pagos",
        label="Pagos",
        description="Pagos planificados (tc_planned_payment).",
        tables=("tc_planned_payment",),
    ),
    "gastos": BackupModuleDef(
        id="gastos",
        label="Gastos",
        description="Gastos registrados (transacciones expense).",
        tables=("tr_transaction",),
        transaction_filter=_gastos_row,
    ),
    "chanchito": BackupModuleDef(
        id="chanchito",
        label="Chanchito",
        description="Metas de ahorro y cuentas del chanchito.",
        tables=("tr_goal",),
        include_chanchito_prefs=True,
    ),
    "categorias": BackupModuleDef(
        id="categorias",
        label="Categorías",
        description="Presupuesto y categorías (tc_budget).",
        tables=("tc_budget",),
    ),
    "control": BackupModuleDef(
        id="control",
        label="Control",
        description="Traspasos entre cubetas (transacciones transfer).",
        tables=("tr_transaction",),
        transaction_filter=_control_row,
    ),
}


def list_backup_modules() -> list[BackupModuleDef]:
    return [BACKUP_MODULES[k] for k in ("full", "movimientos", "sueldo", "extras", "pagos", "gastos", "chanchito", "categorias", "control")]


def resolve_module_id(module: str | None) -> str:
    mid = (module or "full").strip().lower()
    if mid not in BACKUP_MODULES:
        raise ValueError(f"Módulo de backup inválido: {module}")
    return mid


def quote_table(name: str, dialect: str) -> str:
    if dialect == "mysql":
        return f"`{name}`"
    return f'"{name}"'


def fallback_for_not_null(column_info: dict[str, object]) -> object | None:
    col_type = column_info.get("type")
    try:
        py_type = getattr(col_type, "python_type")
    except Exception:
        py_type = None
    if py_type is str:
        return ""
    if py_type is bool:
        return False
    if py_type in (int, float):
        return 0
    return None


def canonical_columns_for_table(table_name: str, inspector) -> list[str]:
    """Columnas exportadas según el esquema actual del modelo, conservando extras reales de la BD."""
    model_table = Base.metadata.tables.get(table_name)
    model_cols = [str(col.name) for col in model_table.columns] if model_table is not None else []
    db_cols = [str(c["name"]) for c in inspector.get_columns(table_name)]
    return model_cols + [name for name in db_cols if name not in model_cols]


def _append_backup_meta_sheet(
    wb: Workbook,
    *,
    module_id: str,
    table_names: list[str],
    include_chanchito_prefs: bool,
) -> None:
    ws = wb.create_sheet(title=BACKUP_META_SHEET)
    exported_at = datetime.now(UTC).isoformat()
    ws.append(["key", "value"])
    ws.append(["schema_version", BACKUP_SCHEMA_VERSION])
    ws.append(["module_id", module_id])
    ws.append(["exported_at", exported_at])
    ws.append(["tables", ",".join(table_names)])
    ws.append(["include_chanchito_prefs", "1" if include_chanchito_prefs else "0"])


def _append_table_sheet(
    db: Session,
    wb: Workbook,
    *,
    table_name: str,
    dialect: str,
    inspector,
    row_filter: TransactionFilter = None,
) -> None:
    ws = wb.create_sheet(title=table_name[:31])
    col_names = canonical_columns_for_table(table_name, inspector)
    ws.append(col_names)
    quoted = quote_table(table_name, dialect)
    rows = db.execute(text(f"SELECT * FROM {quoted}")).mappings().all()
    for row in rows:
        mapping = dict(row)
        if row_filter is not None and table_name == "tr_transaction" and not row_filter(mapping):
            continue
        ws.append([mapping.get(c) for c in col_names])


def _append_chanchito_prefs_sheet(db: Session, wb: Workbook) -> None:
    ws = wb.create_sheet(title=CHANCHITO_PREFS_SHEET[:31])
    ws.append(["int_user_id", "json_savings_accounts"])
    for user in db.query(User).order_by(User.id.asc()).all():
        prefs = user.preferences if isinstance(user.preferences, dict) else {}
        accounts = prefs.get("savingsAccounts")
        if isinstance(accounts, list) and accounts:
            ws.append([user.id, json.dumps(accounts, ensure_ascii=False)])


def build_module_workbook(db: Session, module_id: str) -> tuple[BytesIO, str]:
    module = BACKUP_MODULES[module_id]
    bind = db.get_bind()
    inspector = inspect(bind)
    dialect = bind.dialect.name

    wb = Workbook()
    default_ws = wb.active
    wb.remove(default_ws)
    exported_tables: list[str] = []
    include_chanchito = False

    if module_id == "full":
        table_names = sorted(inspector.get_table_names())
        exported_tables = list(table_names)
        _append_backup_meta_sheet(wb, module_id=module_id, table_names=exported_tables, include_chanchito_prefs=False)
        for table_name in table_names:
            _append_table_sheet(db, wb, table_name=table_name, dialect=dialect, inspector=inspector)
    else:
        exported_tables = [table_name for table_name in module.tables if table_name in inspector.get_table_names()]
        include_chanchito = module.include_chanchito_prefs
        _append_backup_meta_sheet(
            wb,
            module_id=module_id,
            table_names=exported_tables,
            include_chanchito_prefs=include_chanchito,
        )
        for table_name in module.tables:
            if table_name not in inspector.get_table_names():
                continue
            _append_table_sheet(
                db,
                wb,
                table_name=table_name,
                dialect=dialect,
                inspector=inspector,
                row_filter=module.transaction_filter,
            )
        if module.include_chanchito_prefs:
            _append_chanchito_prefs_sheet(db, wb)

    if not exported_tables and not include_chanchito:
        raise ValueError("No hay datos para exportar en este módulo.")

    stamp = datetime.now(UTC).strftime("%Y-%m-%d_%H-%M-%S")
    filename = f"backup_{module_id}_{stamp}.xlsx"
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf, filename


def _delete_transaction_subset(db: Session, dialect: str, row_filter: TransactionFilter) -> None:
    quoted = quote_table("tr_transaction", dialect)
    rows = db.execute(text(f"SELECT * FROM {quoted}")).mappings().all()
    ids_to_delete: list[str] = []
    for row in rows:
        mapping = dict(row)
        if row_filter is not None and row_filter(mapping):
            rid = mapping.get("str_id")
            if rid is not None:
                ids_to_delete.append(str(rid))
    if not ids_to_delete:
        return
    for rid in ids_to_delete:
        db.execute(
            text(f"DELETE FROM {quoted} WHERE str_id = :id"),
            {"id": rid},
        )


def _repair_sidebar_metric_indexes(db: Session) -> None:
    """Quita índice único obsoleto en str_path y asegura la restricción por periodo."""
    bind = db.get_bind()
    if bind.dialect.name != "mysql":
        return
    inspector = inspect(bind)
    if "tc_sidebar_metric" not in inspector.get_table_names():
        return
    quoted = quote_table("tc_sidebar_metric", "mysql")
    for idx in inspector.get_indexes("tc_sidebar_metric"):
        if idx.get("name") == "ix_tc_sidebar_metric_str_path" and idx.get("unique"):
            db.execute(text(f"ALTER TABLE {quoted} DROP INDEX ix_tc_sidebar_metric_str_path"))
            db.execute(text(f"CREATE INDEX ix_tc_sidebar_metric_str_path ON {quoted} (str_path)"))
            break
    inspector = inspect(bind)
    col_names = {str(c["name"]) for c in inspector.get_columns("tc_sidebar_metric")}
    if not {"int_period_year", "int_period_month"}.issubset(col_names):
        return
    index_names = {str(idx["name"]) for idx in inspector.get_indexes("tc_sidebar_metric")}
    if "uq_tc_sidebar_metric_path_period" not in index_names:
        db.execute(
            text(
                f"CREATE UNIQUE INDEX uq_tc_sidebar_metric_path_period "
                f"ON {quoted} (str_path, int_period_year, int_period_month)"
            )
        )


def _prepare_sidebar_metric_row(payload: dict[str, object], valid_cols: set[str]) -> dict[str, object] | None:
    path = str(payload.get("str_path") or "").strip()
    if not path:
        return None
    now = datetime.now(UTC)
    row = {k: v for k, v in payload.items() if k in valid_cols and k != "int_id"}
    if "int_period_year" in valid_cols and row.get("int_period_year") is None:
        row["int_period_year"] = now.year
    if "int_period_month" in valid_cols and row.get("int_period_month") is None:
        row["int_period_month"] = now.month
    return row


def _merge_sidebar_metric_rows(rows: list[dict[str, object]], *, has_period: bool) -> list[dict[str, object]]:
    merged: dict[tuple[object, ...], dict[str, object]] = {}
    for raw in rows:
        prepared = raw
        path = str(prepared.get("str_path") or "").strip()
        if has_period:
            key = (path, int(prepared.get("int_period_year") or 0), int(prepared.get("int_period_month") or 0))
        else:
            key = (path,)
        existing = merged.get(key)
        if existing is None:
            merged[key] = dict(prepared)
            continue
        existing["int_visits"] = int(existing.get("int_visits") or 0) + int(prepared.get("int_visits") or 0)
        label = str(prepared.get("str_label") or "").strip()
        if label:
            existing["str_label"] = label
    return list(merged.values())


def _insert_sidebar_metric_rows(
    db: Session,
    dialect: str,
    rows: list[dict[str, object]],
    *,
    valid_cols: list[str],
) -> None:
    if not rows:
        return
    col_set = set(valid_cols)
    has_period = {"int_period_year", "int_period_month"}.issubset(col_set)
    prepared_rows: list[dict[str, object]] = []
    for payload in rows:
        row = _prepare_sidebar_metric_row(payload, col_set)
        if row is not None:
            prepared_rows.append(row)
    for row in _merge_sidebar_metric_rows(prepared_rows, has_period=has_period):
        cols = [c for c in row.keys() if c in col_set]
        if not cols:
            continue
        quoted = quote_table("tc_sidebar_metric", dialect)
        col_sql = ", ".join(f"`{c}`" if dialect == "mysql" else f'"{c}"' for c in cols)
        val_sql = ", ".join(f":{c}" for c in cols)
        params = {c: row[c] for c in cols}
        if dialect == "mysql":
            updates = ", ".join(
                f"`{c}` = VALUES(`{c}`)"
                for c in cols
                if c not in ("str_path", "int_period_year", "int_period_month")
            )
            if updates:
                sql = (
                    f"INSERT INTO {quoted} ({col_sql}) VALUES ({val_sql}) "
                    f"ON DUPLICATE KEY UPDATE {updates}"
                )
            else:
                sql = f"INSERT IGNORE INTO {quoted} ({col_sql}) VALUES ({val_sql})"
            try:
                db.execute(text(sql), params)
            except IntegrityError:
                db.execute(text(f"INSERT IGNORE INTO {quoted} ({col_sql}) VALUES ({val_sql})"), params)
        else:
            db.execute(text(f"INSERT INTO {quoted} ({col_sql}) VALUES ({val_sql})"), params)


def _import_chanchito_prefs(db: Session, wb: Workbook) -> None:
    if CHANCHITO_PREFS_SHEET not in wb.sheetnames:
        return
    ws = wb[CHANCHITO_PREFS_SHEET]
    rows = list(ws.iter_rows(values_only=True))
    if len(rows) < 2:
        return
    for data_row in rows[1:]:
        if not data_row or data_row[0] is None:
            continue
        user_id = int(data_row[0])
        raw_json = data_row[1]
        if raw_json is None or raw_json == "":
            continue
        accounts = json.loads(raw_json) if isinstance(raw_json, str) else raw_json
        if not isinstance(accounts, list):
            continue
        user = db.query(User).filter(User.id == user_id).first()
        if user is None:
            continue
        cur = merge_stored_preferences_for_user(user)
        cur["savingsAccounts"] = accounts
        user.preferences = cur
        db.add(user)


def import_module_workbook(db: Session, content: bytes, module_id: str) -> None:
    module = BACKUP_MODULES[module_id]
    bind = db.get_bind()
    inspector = inspect(bind)
    dialect = bind.dialect.name
    table_names = sorted(inspector.get_table_names())

    wb = load_workbook(filename=BytesIO(content), data_only=True)
    sheet_names = {name for name in wb.sheetnames if name != BACKUP_META_SHEET}

    if module_id == "full":
        import_tables = [name for name in table_names if name in sheet_names]
    else:
        import_tables = [name for name in module.tables if name in sheet_names]
        if module.include_chanchito_prefs and CHANCHITO_PREFS_SHEET in sheet_names:
            pass  # handled separately

    if not import_tables and not (module.include_chanchito_prefs and CHANCHITO_PREFS_SHEET in sheet_names):
        raise ValueError("El Excel no contiene hojas válidas para este módulo.")

    columns_by_table: dict[str, list[str]] = {}
    column_meta_by_table: dict[str, dict[str, dict[str, object]]] = {}
    for t in import_tables:
        cols = inspector.get_columns(t)
        columns_by_table[t] = [str(c["name"]) for c in cols]
        column_meta_by_table[t] = {str(c["name"]): c for c in cols}

    if dialect == "mysql":
        db.execute(text("SET FOREIGN_KEY_CHECKS=0"))

    if "tc_sidebar_metric" in import_tables:
        _repair_sidebar_metric_indexes(db)

    if module_id == "full":
        for table_name in reversed(import_tables):
            quoted = quote_table(table_name, dialect)
            db.execute(text(f"DELETE FROM {quoted}"))
    else:
        for table_name in reversed(import_tables):
            quoted = quote_table(table_name, dialect)
            if table_name == "tr_transaction" and module.transaction_filter is not None:
                _delete_transaction_subset(db, dialect, module.transaction_filter)
            else:
                db.execute(text(f"DELETE FROM {quoted}"))

    for table_name in import_tables:
        ws = wb[table_name]
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue
        header = [str(x).strip() if x is not None else "" for x in rows[0]]
        valid_cols = columns_by_table.get(table_name, [])
        quoted = quote_table(table_name, dialect)
        sidebar_batch: list[dict[str, object]] = []
        for data_row in rows[1:]:
            payload: dict[str, object] = {}
            for idx, col in enumerate(header):
                if not col or col not in valid_cols:
                    continue
                val = data_row[idx] if idx < len(data_row) else None
                col_meta = column_meta_by_table.get(table_name, {}).get(col, {})
                is_nullable = bool(col_meta.get("nullable", True))
                if val is None and not is_nullable:
                    fallback = fallback_for_not_null(col_meta)
                    if fallback is not None:
                        val = fallback
                    elif col_meta.get("default") is not None:
                        continue
                payload[col] = val
            if not payload:
                continue
            if table_name == "tr_transaction" and module.transaction_filter is not None:
                if not module.transaction_filter(payload):
                    continue
            if table_name == "tc_sidebar_metric":
                sidebar_batch.append(payload)
                continue
            cols = list(payload.keys())
            col_sql = ", ".join(f"`{c}`" if dialect == "mysql" else f'"{c}"' for c in cols)
            val_sql = ", ".join(f":{c}" for c in cols)
            db.execute(text(f"INSERT INTO {quoted} ({col_sql}) VALUES ({val_sql})"), payload)
        if table_name == "tc_sidebar_metric":
            _insert_sidebar_metric_rows(db, dialect, sidebar_batch, valid_cols=valid_cols)

    if module.include_chanchito_prefs:
        _import_chanchito_prefs(db, wb)

    if dialect == "mysql":
        db.execute(text("SET FOREIGN_KEY_CHECKS=1"))
