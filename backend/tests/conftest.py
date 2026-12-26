"""Test fixtures.

DB tests run against a real PostgreSQL+pgvector database (TEST_DATABASE_URL). The schema is
migrated once per session with Alembic (so migrations themselves are tested), and each test
runs inside a transaction that is rolled back, keeping tests isolated and fast.
"""

import os
from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session

# Tests use fake encoders; never load a real model at app startup.
os.environ.setdefault("TRIALGRAPH_PRELOAD_EMBEDDING_MODEL", "false")

from app.core.db import get_db
from app.main import create_app

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://trialgraph@localhost:5433/trialgraph_test"
)
BACKEND_DIR = os.path.dirname(os.path.dirname(__file__))


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    eng = create_engine(TEST_DATABASE_URL)
    try:
        with eng.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:  # pragma: no cover - environment dependent
        pytest.skip(f"test database unavailable: {exc}")
    with eng.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    cfg = Config(os.path.join(BACKEND_DIR, "alembic.ini"))
    cfg.attributes["url"] = TEST_DATABASE_URL
    command.upgrade(cfg, "head")
    eng.dispose()  # database-level settings (migration 0008) apply to new connections only
    yield eng
    eng.dispose()


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    """Session bound to an outer transaction that is always rolled back.

    ``join_transaction_mode="create_savepoint"`` lets code under test call commit()
    (pipelines do) without escaping the test transaction.
    """
    conn = engine.connect()
    trans = conn.begin()
    session = Session(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)
    try:
        yield session
    finally:
        session.close()
        trans.rollback()
        conn.close()


@pytest.fixture
def client(db: Session) -> Iterator[TestClient]:
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def _fresh_statistics_cache() -> Iterator[None]:
    """Each test sees its own data, not statistics cached by an earlier test."""
    from app.api.v1 import stats

    stats._cache.clear()
    yield
    stats._cache.clear()
