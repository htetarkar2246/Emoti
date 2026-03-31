from __future__ import annotations

import logging

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from app.db.session import Base

logger = logging.getLogger(__name__)


def required_table_names() -> list[str]:
    return sorted(Base.metadata.tables.keys())


def existing_table_names(engine: Engine) -> list[str]:
    return sorted(inspect(engine).get_table_names())


def missing_required_tables(engine: Engine) -> list[str]:
    existing = set(existing_table_names(engine))
    return [name for name in required_table_names() if name not in existing]


def bootstrap_schema(engine: Engine) -> dict[str, object]:
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))

    before_missing = missing_required_tables(engine)
    if before_missing:
        logger.warning("Database schema missing tables before bootstrap: %s", ", ".join(before_missing))
    else:
        logger.info("Database schema already contains all required tables")

    Base.metadata.create_all(bind=engine)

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
    }
