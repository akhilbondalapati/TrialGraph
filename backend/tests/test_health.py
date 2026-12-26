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


def test_startup_preloads_the_default_model(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import get_settings
    from app.embeddings import encoder as enc_mod
    from app.embeddings.encoder import HashingEncoder, register_encoder, resolve_spec

    seen: list[str] = []

    class Recording(HashingEncoder):
        def encode_query(self, text: str):  # type: ignore[no-untyped-def]
            seen.append(text)
            return super().encode_query(text)

    name = resolve_spec(get_settings().embedding_model).name
    monkeypatch.setitem(enc_mod._ENCODERS, name, enc_mod._ENCODERS.get(name))
    register_encoder(name, Recording())
    monkeypatch.setattr(get_settings(), "preload_embedding_model", True)
    with TestClient(create_app()) as c:
        assert c.get("/health").status_code == 200
    assert seen == ["warm-up"]


def test_startup_survives_a_model_that_cannot_load(monkeypatch: pytest.MonkeyPatch) -> None:
    from app import main
    from app.core.config import get_settings

    def boom(*args: object, **kwargs: object) -> None:
        raise OSError("model not in the offline cache")

    monkeypatch.setattr(main, "get_encoder", boom)
    monkeypatch.setattr(get_settings(), "preload_embedding_model", True)
    assert main.preload_default_encoder() is False
    with TestClient(main.create_app()) as c:
        assert c.get("/health").status_code == 200
