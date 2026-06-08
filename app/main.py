from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app import models as _models  # noqa: F401 — registrar todas las tablas en Base.metadata antes de create_all
from app.config import settings
from app.database import Base, SessionLocal, engine
from app.db_migrations import (
    drop_all_app_tables,
    ensure_budget_columns,
    ensure_bucket_columns,
    ensure_planned_payment_columns,
    ensure_transaction_created_at,
    ensure_transaction_sort_order,
    ensure_salary_profile_columns,
    ensure_tm_user_extra_columns,
)
from app.models import User
from app.routers import admin, auth, budget, finance, goals, planner, statements, transactions, users
from app.uploads import UPLOADS_ROOT, ensure_upload_dirs


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Solo borrar tablas con RECREATE_DB_SCHEMA=true (desarrollo). No usar "schema no actual"
    # como disparador: un fallo puntual del inspector o una BD vacía intermedia podía vaciar
    # la BD y dejar arranques sin tm_user si create_all no llegaba a ejecutarse como se esperaba.
    if settings.recreate_db_schema:
        drop_all_app_tables()
    Base.metadata.create_all(bind=engine)
    ensure_tm_user_extra_columns()
    ensure_bucket_columns()
    ensure_budget_columns()
    ensure_salary_profile_columns()
    ensure_planned_payment_columns()
    ensure_transaction_created_at()
    ensure_transaction_sort_order()
    ensure_upload_dirs()
    admins = settings.admin_bootstrap_email_list
    if admins:
        db = SessionLocal()
        try:
            rows = db.query(User).filter(User.email.in_(admins)).all()
            for row in rows:
                if row.role != "admin":
                    row.role = "admin"
                    db.add(row)
            db.commit()
        finally:
            db.close()
    yield


app = FastAPI(title="5Coin API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

api = "/api/v1"
app.include_router(auth.router, prefix=api)
app.include_router(finance.router, prefix=api)
app.include_router(transactions.router, prefix=api)
app.include_router(statements.router, prefix=api)
app.include_router(goals.router, prefix=api)
app.include_router(budget.router, prefix=api)
app.include_router(users.router, prefix=api)
app.include_router(planner.router, prefix=api)
app.include_router(admin.router, prefix=api)

app.mount("/uploads", StaticFiles(directory=str(UPLOADS_ROOT)), name="uploads")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
