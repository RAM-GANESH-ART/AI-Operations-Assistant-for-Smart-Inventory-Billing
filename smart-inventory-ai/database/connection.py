"""
Database Connection and Configuration Module
AI Operations Assistant for Smart Inventory & Billing
GLA University – Semester 3 Main Project
Target: PostgreSQL 16
"""

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Generator, Optional
import psycopg2
from psycopg2.extensions import connection as PgConnection, cursor as PgCursor
from psycopg2.extras import RealDictCursor


def _load_env_files() -> None:
    """Load .env.local and .env from repo root if present (process env wins)."""
    repo_root = Path(__file__).resolve().parents[2]
    for filename in (".env.local", ".env"):
        env_path = repo_root / filename
        if not env_path.exists():
            continue
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key:
                os.environ.setdefault(key, value)


_load_env_files()

# Database Configuration Defaults
DATABASE_URL = os.getenv("DATABASE_URL")
DATABASE_URL_UNPOOLED = os.getenv("DATABASE_URL_UNPOOLED")
DB_NAME = os.getenv("SMART_INV_DB_NAME", "smart_inventory_db")
DB_USER = os.getenv("SMART_INV_DB_USER", "postgres")
DB_PASSWORD = os.getenv("SMART_INV_DB_PASSWORD", "postgres")
DB_HOST = os.getenv("SMART_INV_DB_HOST", "localhost")
DB_PORT = int(os.getenv("SMART_INV_DB_PORT", "5432"))


def get_db_url(unpooled: bool = False) -> str:
    """Return standard SQLAlchemy / psycopg2 database URL."""
    if unpooled and DATABASE_URL_UNPOOLED:
        return DATABASE_URL_UNPOOLED
    if DATABASE_URL:
        return DATABASE_URL
    return f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"


def create_connection(dbname: Optional[str] = None, unpooled: bool = False) -> PgConnection:
    """Create a new raw psycopg2 connection."""
    if unpooled and DATABASE_URL_UNPOOLED and not dbname:
        return psycopg2.connect(DATABASE_URL_UNPOOLED)
    if DATABASE_URL and not dbname:
        return psycopg2.connect(DATABASE_URL)
    target_db = dbname or DB_NAME
    return psycopg2.connect(
        dbname=target_db,
        user=DB_USER,
        password=DB_PASSWORD,
        host=DB_HOST,
        port=DB_PORT,
    )


@contextmanager
def get_connection(
    dbname: Optional[str] = None, unpooled: bool = False
) -> Generator[PgConnection, None, None]:
    """Context manager for managing connection lifecycle with auto-commit/rollback."""
    conn = create_connection(dbname, unpooled=unpooled)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@contextmanager
def get_cursor(
    dict_cursor: bool = False, dbname: Optional[str] = None
) -> Generator[PgCursor, None, None]:
    """Context manager for executing SQL queries inside a transaction."""
    cursor_factory = RealDictCursor if dict_cursor else None
    with get_connection(dbname) as conn:
        with conn.cursor(cursor_factory=cursor_factory) as cur:
            yield cur
