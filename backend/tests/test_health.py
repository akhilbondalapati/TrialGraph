import pytest
from fastapi.testclient import TestClient

from app.main import create_app


def test_health_does_not_touch_database() -> None:
    with TestClient(create_app()) as c:
        r = c.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


@pytest.mark.db
def test_ready_reports_extensions_and_migration(client: TestClient) -> None:
    r = client.get("/ready")
    assert r.status_code == 200, r.text
    checks = r.json()["checks"]
    assert checks["pgvector"] == "ok"
    assert checks["pg_trgm"] == "ok"
    assert checks["migration"] != "missing"


def test_unknown_route_uses_error_envelope() -> None:
    with TestClient(create_app()) as c:
        r = c.get("/api/v1/does-not-exist")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"
