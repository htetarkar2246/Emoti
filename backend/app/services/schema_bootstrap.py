from __future__ import annotations

import logging

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.db.session import Base
from app.models.models import User
from app.services.admin_acl import reconcile_single_admin

logger = logging.getLogger(__name__)


def required_table_names() -> list[str]:
    return sorted(Base.metadata.tables.keys())


def existing_table_names(engine: Engine) -> list[str]:
    return sorted(inspect(engine).get_table_names())


def missing_required_tables(engine: Engine) -> list[str]:
    existing = set(existing_table_names(engine))
    return [name for name in required_table_names() if name not in existing]


def _ensure_users_is_admin_column(engine: Engine) -> bool:
    if "users" not in existing_table_names(engine):
        return False

    columns = {column["name"] for column in inspect(engine).get_columns("users")}
    if "is_admin" in columns:
        return False

    ddl = "ALTER TABLE users ADD COLUMN is_admin BOOLEAN NOT NULL DEFAULT false"
    if engine.dialect.name == "sqlite":
        ddl = "ALTER TABLE users ADD COLUMN is_admin BOOLEAN NOT NULL DEFAULT 0"

    with engine.begin() as conn:
        conn.execute(text(ddl))
    logger.warning("Database schema bootstrap added missing users.is_admin column")
    return True


def _reconcile_admin_state(engine: Engine) -> str | None:
    with Session(engine) as db:
        selected = reconcile_single_admin(db)
        db.commit()
        return selected.username if selected else None


def bootstrap_schema(engine: Engine) -> dict[str, object]:
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))

    before_missing = missing_required_tables(engine)
    if before_missing:
        logger.warning("Database schema missing tables before bootstrap: %s", ", ".join(before_missing))
    else:
        logger.info("Database schema already contains all required tables")

    Base.metadata.create_all(bind=engine)
    added_is_admin = _ensure_users_is_admin_column(engine)
    selected_admin = _reconcile_admin_state(engine)

    after_missing = missing_required_tables(engine)
    if after_missing:
        raise RuntimeError(f"Schema bootstrap failed; missing tables remain: {', '.join(after_missing)}")

    if before_missing:
        logger.info("Database schema bootstrap recreated missing tables: %s", ", ".join(before_missing))
    else:
        logger.info("Database schema bootstrap completed with no missing tables")

    return {
        "required_tables": required_table_names(),
        "recreated_tables": before_missing,
        "missing_tables": after_missing,
        "added_columns": ["users.is_admin"] if added_is_admin else [],
        "selected_admin_username": selected_admin,
    }
