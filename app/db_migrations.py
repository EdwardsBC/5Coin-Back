from __future__ import annotations

from sqlalchemy import inspect, text

from app.database import engine

# Tablas actuales (prefijos tm_/tr_/tc_) y nombres legacy por si quedaron en la BD.
_APP_TABLES_ORDER = [
    "tr_transaction",
    "tr_goal",
    "tc_planned_payment",
    "tc_salary_profile",
    "tc_budget",
    "tm_user",
    "transactions",
    "goals",
    "budgets",
    "users",
]


def drop_all_app_tables() -> None:
    """Elimina todas las tablas de la app (FK-safe con FOREIGN_KEY_CHECKS)."""
    dialect = engine.dialect.name
    with engine.begin() as conn:
        if dialect == "mysql":
            conn.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        for name in _APP_TABLES_ORDER:
            conn.execute(text(f"DROP TABLE IF EXISTS `{name}`" if dialect == "mysql" else f"DROP TABLE IF EXISTS {name}"))
        if dialect == "mysql":
            conn.execute(text("SET FOREIGN_KEY_CHECKS=1"))


def inspector_table_names() -> set[str]:
    try:
        return set(inspect(engine).get_table_names())
    except Exception:
        return set()


def app_schema_is_current() -> bool:
    """True si existen las tablas principales del esquema actual."""
    names = {t.lower() for t in inspector_table_names()}
    return {"tm_user", "tr_transaction", "tr_goal", "tc_budget"}.issubset(names)


def ensure_tm_user_extra_columns() -> None:
    """Añade columnas nuevas a tm_user sin recrear toda la BD (MySQL)."""
    dialect = engine.dialect.name
    if dialect != "mysql":
        return
    try:
        insp = inspect(engine)
        if "tm_user" not in insp.get_table_names():
            return
        cols = {c["name"].lower() for c in insp.get_columns("tm_user")}
    except Exception:
        return
    stmts: list[str] = []
    if "str_photo_url" not in cols:
        stmts.append("ALTER TABLE tm_user ADD COLUMN str_photo_url VARCHAR(512) NULL")
    if "json_preferences" not in cols:
        stmts.append("ALTER TABLE tm_user ADD COLUMN json_preferences JSON NULL")
    if "str_role" not in cols:
        stmts.append("ALTER TABLE tm_user ADD COLUMN str_role VARCHAR(32) NOT NULL DEFAULT 'user'")
    if "dt_ban_until" not in cols:
        stmts.append("ALTER TABLE tm_user ADD COLUMN dt_ban_until DATETIME NULL")
    if "bit_ban_permanent" not in cols:
        stmts.append("ALTER TABLE tm_user ADD COLUMN bit_ban_permanent TINYINT(1) NOT NULL DEFAULT 0")
    if "dt_last_login_at" not in cols:
        stmts.append("ALTER TABLE tm_user ADD COLUMN dt_last_login_at DATETIME NULL")
    if not stmts:
        return
    with engine.begin() as conn:
        for s in stmts:
            conn.execute(text(s))


def _mysql_columns(table: str) -> set[str]:
    insp = inspect(engine)
    if table not in insp.get_table_names():
        return set()
    return {c["name"].lower() for c in insp.get_columns(table)}


def _sqlite_column_names(conn, table: str) -> set[str]:
    rows = conn.execute(text(f'PRAGMA table_info("{table}")')).fetchall()
    return {str(r[1]).lower() for r in rows}


def ensure_bucket_columns() -> None:
    """Añade columnas de cubeta (necesidades / deseos / ahorros) en transacciones y pagos planificados."""
    dialect = engine.dialect.name
    if dialect == "mysql":
        try:
            cols_tx = _mysql_columns("tr_transaction")
            cols_pp = _mysql_columns("tc_planned_payment")
        except Exception:
            return
        stmts: list[str] = []
        if "str_bucket" not in cols_tx:
            stmts.append(
                "ALTER TABLE tr_transaction ADD COLUMN str_bucket VARCHAR(16) NOT NULL DEFAULT 'needs'"
            )
        if "str_to_bucket" not in cols_tx:
            stmts.append("ALTER TABLE tr_transaction ADD COLUMN str_to_bucket VARCHAR(16) NULL")
        if "str_bucket" not in cols_pp:
            stmts.append(
                "ALTER TABLE tc_planned_payment ADD COLUMN str_bucket VARCHAR(16) NOT NULL DEFAULT 'needs'"
            )
        if "str_category" not in cols_pp:
            stmts.append(
                "ALTER TABLE tc_planned_payment ADD COLUMN str_category VARCHAR(128) NOT NULL DEFAULT 'Pagos'"
            )
        if not stmts:
            return
        with engine.begin() as conn:
            for s in stmts:
                conn.execute(text(s))
        return

    if dialect == "sqlite":
        try:
            with engine.begin() as conn:
                names = set(inspect(engine).get_table_names())
                if "tr_transaction" in names:
                    c = _sqlite_column_names(conn, "tr_transaction")
                    if "str_bucket" not in c:
                        conn.execute(
                            text(
                                "ALTER TABLE tr_transaction ADD COLUMN str_bucket VARCHAR(16) NOT NULL DEFAULT 'needs'"
                            )
                        )
                    if "str_to_bucket" not in c:
                        conn.execute(text("ALTER TABLE tr_transaction ADD COLUMN str_to_bucket VARCHAR(16) NULL"))
                if "tc_planned_payment" in names:
                    c = _sqlite_column_names(conn, "tc_planned_payment")
                    if "str_bucket" not in c:
                        conn.execute(
                            text(
                                "ALTER TABLE tc_planned_payment ADD COLUMN str_bucket VARCHAR(16) NOT NULL DEFAULT 'needs'"
                            )
                        )
                    if "str_category" not in c:
                        conn.execute(
                            text(
                                "ALTER TABLE tc_planned_payment ADD COLUMN str_category VARCHAR(128) NOT NULL DEFAULT 'Pagos'"
                            )
                        )
        except Exception:
            return


def ensure_budget_columns() -> None:
    """Añade metadatos de categoría al presupuesto si la BD viene de un esquema anterior."""
    dialect = engine.dialect.name
    if dialect == "mysql":
        try:
            cols = _mysql_columns("tc_budget")
        except Exception:
            return
        if "json_category_meta" in cols:
            return
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE tc_budget ADD COLUMN json_category_meta JSON NULL"))
        return

    if dialect == "sqlite":
        try:
            with engine.begin() as conn:
                names = set(inspect(engine).get_table_names())
                if "tc_budget" not in names:
                    return
                c = _sqlite_column_names(conn, "tc_budget")
                if "json_category_meta" not in c:
                    conn.execute(text("ALTER TABLE tc_budget ADD COLUMN json_category_meta JSON"))
        except Exception:
            return


def ensure_salary_profile_columns() -> None:
    """Añade habilitado y acreditación automática en perfiles de sueldo."""
    dialect = engine.dialect.name
    if dialect == "mysql":
        try:
            cols = _mysql_columns("tc_salary_profile")
        except Exception:
            return
        stmts: list[str] = []
        if "json_custom_pay_dates" not in cols:
            stmts.append("ALTER TABLE tc_salary_profile ADD COLUMN json_custom_pay_dates JSON NULL")
        if "str_last_pay_date" not in cols:
            stmts.append("ALTER TABLE tc_salary_profile ADD COLUMN str_last_pay_date VARCHAR(32) NULL")
        if "bln_enabled" not in cols:
            stmts.append("ALTER TABLE tc_salary_profile ADD COLUMN bln_enabled TINYINT(1) NOT NULL DEFAULT 1")
        if "bln_auto_credit" not in cols:
            stmts.append("ALTER TABLE tc_salary_profile ADD COLUMN bln_auto_credit TINYINT(1) NOT NULL DEFAULT 0")
        if not stmts:
            return
        with engine.begin() as conn:
            for s in stmts:
                conn.execute(text(s))
        return

    if dialect == "sqlite":
        try:
            with engine.begin() as conn:
                names = set(inspect(engine).get_table_names())
                if "tc_salary_profile" not in names:
                    return
                c = _sqlite_column_names(conn, "tc_salary_profile")
                if "json_custom_pay_dates" not in c:
                    conn.execute(text("ALTER TABLE tc_salary_profile ADD COLUMN json_custom_pay_dates JSON"))
                if "str_last_pay_date" not in c:
                    conn.execute(text("ALTER TABLE tc_salary_profile ADD COLUMN str_last_pay_date VARCHAR(32)"))
                if "bln_enabled" not in c:
                    conn.execute(
                        text("ALTER TABLE tc_salary_profile ADD COLUMN bln_enabled INTEGER NOT NULL DEFAULT 1")
                    )
                if "bln_auto_credit" not in c:
                    conn.execute(
                        text("ALTER TABLE tc_salary_profile ADD COLUMN bln_auto_credit INTEGER NOT NULL DEFAULT 0")
                    )
        except Exception:
            return


def ensure_transaction_created_at() -> None:
    """Marca de creación en movimientos para ordenar por último agregado."""
    dialect = engine.dialect.name
    if dialect == "mysql":
        try:
            cols = _mysql_columns("tr_transaction")
        except Exception:
            return
        with engine.begin() as conn:
            if "dt_created_at" not in cols:
                conn.execute(text("ALTER TABLE tr_transaction ADD COLUMN dt_created_at DATETIME NULL"))
            conn.execute(
                text(
                    """
                    UPDATE tr_transaction
                    SET dt_created_at = STR_TO_DATE(CONCAT(LEFT(str_date, 10), ' 12:00:00'), '%Y-%m-%d %H:%i:%s')
                    WHERE dt_created_at IS NULL AND CHAR_LENGTH(str_date) >= 10
                    """
                )
            )
        return

    if dialect == "sqlite":
        try:
            with engine.begin() as conn:
                names = set(inspect(engine).get_table_names())
                if "tr_transaction" not in names:
                    return
                c = _sqlite_column_names(conn, "tr_transaction")
                if "dt_created_at" not in c:
                    conn.execute(text("ALTER TABLE tr_transaction ADD COLUMN dt_created_at DATETIME"))
                conn.execute(
                    text(
                        """
                        UPDATE tr_transaction
                        SET dt_created_at = substr(str_date, 1, 10) || ' 12:00:00'
                        WHERE dt_created_at IS NULL AND length(str_date) >= 10
                        """
                    )
                )
        except Exception:
            return


def ensure_transaction_sort_order() -> None:
    """Orden manual de movimientos en la vista por mes."""
    dialect = engine.dialect.name
    if dialect == "mysql":
        try:
            cols = _mysql_columns("tr_transaction")
        except Exception:
            return
        if "int_sort_order" in cols:
            return
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE tr_transaction ADD COLUMN int_sort_order INT NULL"))
        return

    if dialect == "sqlite":
        try:
            with engine.begin() as conn:
                names = set(inspect(engine).get_table_names())
                if "tr_transaction" not in names:
                    return
                c = _sqlite_column_names(conn, "tr_transaction")
                if "int_sort_order" not in c:
                    conn.execute(text("ALTER TABLE tr_transaction ADD COLUMN int_sort_order INTEGER"))
        except Exception:
            return


def ensure_planned_payment_columns() -> None:
    """Añade fechas personalizadas y acreditación automática en pagos planificados."""
    dialect = engine.dialect.name
    if dialect == "mysql":
        try:
            cols = _mysql_columns("tc_planned_payment")
        except Exception:
            return
        stmts: list[str] = []
        if "json_custom_pay_dates" not in cols:
            stmts.append("ALTER TABLE tc_planned_payment ADD COLUMN json_custom_pay_dates JSON NULL")
        if "bln_auto_credit" not in cols:
            stmts.append("ALTER TABLE tc_planned_payment ADD COLUMN bln_auto_credit TINYINT(1) NOT NULL DEFAULT 0")
        if not stmts:
            return
        with engine.begin() as conn:
            for s in stmts:
                conn.execute(text(s))
        return

    if dialect == "sqlite":
        try:
            with engine.begin() as conn:
                names = set(inspect(engine).get_table_names())
                if "tc_planned_payment" not in names:
                    return
                c = _sqlite_column_names(conn, "tc_planned_payment")
                if "json_custom_pay_dates" not in c:
                    conn.execute(text("ALTER TABLE tc_planned_payment ADD COLUMN json_custom_pay_dates JSON"))
                if "bln_auto_credit" not in c:
                    conn.execute(
                        text("ALTER TABLE tc_planned_payment ADD COLUMN bln_auto_credit INTEGER NOT NULL DEFAULT 0")
                    )
        except Exception:
            return
