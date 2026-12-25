"""Liveness and readiness probes (unversioned, used by Docker/orchestrators)."""

from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.db import get_db

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    """Process is up. Never touches dependencies."""
    return {"status": "ok"}


@router.get("/ready")
def ready(db: Session = Depends(get_db)) -> JSONResponse:
    """Ready to serve: database reachable, required extensions and migrations present."""
    checks: dict[str, Any] = {}
    try:
        exts = set(db.execute(text("SELECT extname FROM pg_extension")).scalars())
        checks["database"] = "ok"
        checks["pgvector"] = "ok" if "vector" in exts else "missing"
        checks["pg_trgm"] = "ok" if "pg_trgm" in exts else "missing"
        version = db.execute(text("SELECT version_num FROM alembic_version")).scalar()
        checks["migration"] = version or "missing"
    except Exception as exc:  # readiness must report, not raise
        checks["database"] = f"error: {type(exc).__name__}"
    ok = checks.get("database") == "ok" and all(
        v != "missing" for k, v in checks.items() if k != "database"
    )
    return JSONResponse(
        status_code=200 if ok else 503,
        content={"status": "ok" if ok else "unavailable", "checks": checks},
    )
