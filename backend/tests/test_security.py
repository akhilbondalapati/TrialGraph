"""Hostile and malformed input: the API must answer with its JSON error envelope, never run
user text as SQL, and never reflect arbitrary header values."""

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.main import API_CSP, create_app
from app.models import Trial


def test_every_response_has_security_headers(client: TestClient) -> None:
    for path in ("/health", "/api/v1/search?mode=lexical&q=x", "/api/v1/nope"):
        r = client.get(path)
        assert r.headers["x-content-type-options"] == "nosniff"
        assert r.headers["x-frame-options"] == "DENY"
        assert r.headers["referrer-policy"] == "no-referrer"
        assert r.headers["content-security-policy"] == API_CSP


def test_interactive_docs_are_not_blocked_by_the_api_csp(client: TestClient) -> None:
    r = client.get("/docs")
    assert r.status_code == 200
    assert "content-security-policy" not in r.headers
    assert r.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/search?mode=lexical&q=%00",
        "/api/v1/search?mode=lexical&q=lung%00cancer",
        "/api/v1/entities?q=%00",
        "/api/v1/search?condition=%00",
        "/api/v1/entities/drug/CHEMBL%00",
    ],
)
def test_nul_bytes_are_rejected_not_sent_to_postgres(client: TestClient, path: str) -> None:
    r = client.get(path)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"


@pytest.mark.parametrize(
    "q",
    [
        "cancer'; DROP TABLE trials;--",
        "a & | ! ( ) : * \\ ' <-> !!",
        "' OR 1=1 --",
        "%_%",
    ],
)
def test_sql_and_tsquery_syntax_in_queries_is_plain_text(
    client: TestClient, db: Session, q: str
) -> None:
    before = db.execute(select(func.count()).select_from(Trial)).scalar()
    for path in ("/api/v1/search", "/api/v1/entities"):
        params = {"q": q, "mode": "lexical"} if path.endswith("search") else {"q": q}
        r = client.get(path, params=params)
        assert r.status_code == 200, r.text
    assert db.execute(select(func.count()).select_from(Trial)).scalar() == before


def test_like_wildcards_in_text_filters_match_literally(client: TestClient) -> None:
    r = client.get("/api/v1/search", params={"sponsor": "%"})
    assert r.status_code == 200
    assert r.json()["total"] == 0


def test_filter_values_are_bounded(client: TestClient) -> None:
    r = client.get("/api/v1/search", params={"condition": "x" * 201})
    assert r.status_code == 422
    r = client.get("/api/v1/search", params={"condition": [f"c{i}" for i in range(21)]})
    assert r.status_code == 422
    r = client.get("/api/v1/search", params={"condition": "x" * 200})
    assert r.status_code == 200


@pytest.mark.parametrize(
    ("supplied", "echoed"),
    [
        ("abc-123_x.y", True),
        ('evil" injected=1', False),
        ("z" * 65, False),
        ("", False),
    ],
)
def test_request_id_is_echoed_only_when_it_looks_like_an_id(
    client: TestClient, supplied: str, echoed: bool
) -> None:
    r = client.get("/health", headers={"x-request-id": supplied} if supplied else {})
    rid = r.headers["x-request-id"]
    assert (rid == supplied) is echoed
    assert len(rid) <= 64


def test_unhandled_errors_use_the_envelope_without_internals() -> None:
    app = create_app()
    boom = APIRouter()

    @boom.get("/boom")
    def _boom() -> None:
        raise RuntimeError("secret internal detail")

    app.include_router(boom)
    r = TestClient(app, raise_server_exceptions=False).get("/boom")
    assert r.status_code == 500
    assert r.json() == {"error": {"code": "internal_error", "message": "Internal server error"}}
    assert "secret" not in r.text
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-request-id"]


def test_only_get_is_allowed(client: TestClient) -> None:
    for method in ("post", "put", "delete", "patch"):
        r = client.request(method.upper(), "/api/v1/search")
        assert r.status_code == 405
        assert r.json()["error"]["code"] == "method_not_allowed"


def test_cors_does_not_grant_unknown_origins(client: TestClient) -> None:
    r = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers
    r = client.options(
        "/api/v1/search",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert r.status_code == 400
    r = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert r.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-credentials" not in r.headers
