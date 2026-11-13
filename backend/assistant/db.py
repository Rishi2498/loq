"""SQLAlchemy database layer for the personal assistant.

The assistant database lives at ``settings.ASSISTANT_DB_PATH`` (defaults to
``backend/memory/assistant.sqlite``) and is physically separate from the
ChromaDB project/vector memory used by Developer Mode.

All access is user-scoped: every row carries ``user_id`` and every query
filters by it. The ``user_id`` itself is never accepted from request
payloads; it is resolved by the ``current_user_id`` dependency from a
trusted request header (development authentication boundary).
"""

from __future__ import annotations

from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from config.settings import settings

BACKEND_DIR = Path(__file__).resolve().parent.parent

Base = declarative_base()

_engine = None
_SessionLocal = None


def _resolve_db_path(value: str) -> str:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = BACKEND_DIR / path
    return str(path.resolve())


def get_engine():
    global _engine
    if _engine is None:
        db_path = _resolve_db_path(settings.ASSISTANT_DB_PATH)
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        _engine = create_engine(
            f"sqlite:///{db_path}",
            connect_args={"check_same_thread": False},
        )
        # NOTE: Schema creation is intentionally NOT performed here.
        # In production, Alembic migrations manage the schema.
        # Use init_db() for development-time idempotent table creation.
    return _engine


def get_session_local():
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(
            bind=get_engine(), autoflush=False, autocommit=False
        )
    return _SessionLocal


def init_db() -> None:
    """Create all tables. Safe to call repeatedly (idempotent).

    Intended for development and test use. In production, schema is
    managed by Alembic migrations (``alembic upgrade head``) rather than
    ``create_all``.
    """
    Base.metadata.create_all(bind=get_engine())


def get_db() -> Generator:
    """Yield a SQLAlchemy session and close it afterwards."""
    db = get_session_local()()
    try:
        yield db
    finally:
        db.close()
