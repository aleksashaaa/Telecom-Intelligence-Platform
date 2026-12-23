"""Database helpers: URL resolution, schema initialisation, DDL execution."""

from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url

from .config import PROJECT_ROOT, SQL_DIR

# Files executed by --init-db, in order. Checks are read-only and run manually.
SCHEMA_FILES = ("01_schema.sql", "02_seed.sql")


def load_env() -> None:
    env_path = PROJECT_ROOT / ".env"
    if not env_path.exists():
        return
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv(env_path)


def resolve_database_url(cli_value: str | None = None) -> str:
    if cli_value:
        return cli_value
    load_env()
    url = os.getenv("DATABASE_URL")
    if not url:
        raise ValueError(
            "DATABASE_URL is not set. Pass --database-url or create .env from .env.example."
        )
    return url


def get_engine(database_url: str) -> Engine:
    return create_engine(database_url, pool_pre_ping=True, future=True)


def create_database_if_missing(database_url: str) -> None:
    url = make_url(database_url)
    if not url.database:
        raise ValueError("Database name is missing from DATABASE_URL")
    admin_url = url.set(database="postgres")
    admin_engine = create_engine(admin_url, future=True)
    try:
        with admin_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            exists = conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :name"),
                {"name": url.database},
            ).scalar()
            if not exists:
                conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    finally:
        admin_engine.dispose()


def init_schema(engine: Engine) -> list[Path]:
    executed: list[Path] = []
    for filename in SCHEMA_FILES:
        sql_file = SQL_DIR / filename
        if not sql_file.exists():
            raise FileNotFoundError(f"Schema file not found: {sql_file}")
        sql = sql_file.read_text(encoding="utf-8")
        with engine.begin() as conn:
            conn.exec_driver_sql(sql)
        executed.append(sql_file)
    return executed
