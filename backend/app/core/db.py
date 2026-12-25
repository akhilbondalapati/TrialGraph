"""Database engine and session management (SQLAlchemy 2.0, psycopg 3).

The API uses synchronous sessions: FastAPI runs sync endpoints in a worker threadpool, and
every request is a handful of short, indexed queries. See docs/adr/0001-sync-sqlalchemy.md.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


def make_engine(url: str | None = None, *, statement_timeout_ms: int | None = None) -> Engine:
    settings = get_settings()
    engine = create_engine(
        url or settings.database_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout_s,
        pool_pre_ping=True,
    )
    timeout = statement_timeout_ms
    if timeout:

        @event.listens_for(engine, "connect")
        def _set_timeout(dbapi_conn, _record):
            with dbapi_conn.cursor() as cur:
                cur.execute(f"SET statement_timeout = {int(timeout)}")
            dbapi_conn.commit()

    return engine


@lru_cache
def get_engine() -> Engine:
    """Engine used by the API: bounded pool + server-side statement timeout."""
    return make_engine(statement_timeout_ms=get_settings().db_statement_timeout_ms)


@lru_cache
def _session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request, always closed."""
    session = _session_factory()()
    try:
        yield session
    finally:
        session.close()


@contextmanager
def session_scope(engine: Engine | None = None) -> Iterator[Session]:
    """Transactional scope for scripts and pipelines (commit on success, rollback on error)."""
    factory = sessionmaker(bind=engine or make_engine(), expire_on_commit=False)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
