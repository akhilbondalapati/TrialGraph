import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.embeddings.encoder import MODELS, HashingEncoder, register_encoder
from app.embeddings.pipeline import (
    DESC_WINDOW_WORDS,
    MAX_DESC_CHUNKS,
    description_windows,
    embed_trials,
    ensure_hnsw_index,
)
from app.ingestion.ctgov.loader import load_page
from app.models import Trial, TrialEmbedding
from app.search.filters import SearchFilters
from app.search.hybrid import rrf_fuse
from app.search.lexical import refresh_lexeme_stats
from app.search.semantic import semantic_search
from tests.factories import CORPUS


def test_rrf_rewards_agreement_and_is_deterministic() -> None:
    fused = rrf_fuse({"a": ["x", "y", "z"], "b": ["y", "x", "w"]})
    assert [d for d, _ in fused][:2] == ["x", "y"]  # tie on score -> best single rank, then id
    assert fused[0][1] == pytest.approx(1 / 61 + 1 / 62)
    assert {d for d, _ in fused} == {"x", "y", "z", "w"}


def test_rrf_single_list_preserves_order() -> None:
    assert [d for d, _ in rrf_fuse({"a": ["c", "a", "b"]})] == ["c", "a", "b"]


def test_description_windows_overlap_and_cap() -> None:
    words = " ".join(f"w{i}" for i in range(1000))
    wins = description_windows(words)
    assert len(wins) == MAX_DESC_CHUNKS
    assert all(len(w.split()) == DESC_WINDOW_WORDS for w in wins)
    assert wins[0].split()[-30:] == wins[1].split()[:30]
    assert description_windows(None) == []
    assert description_windows("short text") == ["short text"]


@pytest.fixture
def hashing(db: Session, monkeypatch) -> HashingEncoder:
    enc = HashingEncoder(dimension=64)
    monkeypatch.setitem(MODELS, "hashing", enc.spec)
    register_encoder(enc.spec.name, enc)
    monkeypatch.setattr(get_settings(), "embedding_model", "hashing")
    load_page(db, CORPUS, run_id=None, source_version=None)
    refresh_lexeme_stats(db)
    stats = embed_trials(db, enc, commit=False)
    ensure_hnsw_index(db, stats.model_id, enc.spec.dimension)
    return enc


@pytest.mark.db
def test_embedding_is_incremental(db: Session, hashing: HashingEncoder) -> None:
    again = embed_trials(db, hashing, commit=False)
    assert again.chunks_embedded == 0
    t = db.get(Trial, "NCT00000003")
    t.brief_summary = "A completely new summary about checkpoint inhibitors"
    db.flush()
    changed = embed_trials(db, hashing, commit=False)
    assert changed.chunks_embedded == 1  # only the head chunk of one trial


@pytest.mark.db
def test_semantic_search_respects_filters(db: Session, hashing: HashingEncoder) -> None:
    hits = semantic_search(db, "pancreatic cancer", SearchFilters(), limit=10)
    assert hits[0].nct_id in {"NCT00000001", "NCT00000002"}
    filtered = semantic_search(
        db, "pancreatic cancer", SearchFilters(countries=["Germany"]), limit=10
    )
    assert [h.nct_id for h in filtered] == ["NCT00000002"]
    assert all(-1.0 <= h.similarity <= 1.0 for h in hits)


@pytest.mark.db
def test_hnsw_partial_index_exists(db: Session, hashing: HashingEncoder) -> None:
    model_id = db.execute(select(TrialEmbedding.model_id).limit(1)).scalar_one()
    idx = db.execute(
        text("SELECT indexdef FROM pg_indexes WHERE indexname = :n"),
        {"n": f"ix_trial_embeddings_hnsw_m{model_id}"},
    ).scalar_one()
    assert "hnsw" in idx
    assert f"model_id = {model_id}" in idx


@pytest.mark.db
@pytest.mark.parametrize("mode", ["semantic", "hybrid"])
def test_modes_via_api_with_filters_and_explanations(client: TestClient, hashing, mode) -> None:
    r = client.get("/api/v1/search", params={"q": "pancreatic cancer", "mode": mode})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["results"]
    assert body["total_is_estimate"] is True
    top = body["results"][0]["explanation"]
    assert top["semantic_rank"] is not None
    r = client.get(
        "/api/v1/search", params={"q": "pancreatic cancer", "mode": mode, "phase": "PHASE3"}
    )
    assert {x["trial"]["nct_id"] for x in r.json()["results"]} <= {"NCT00000002", "NCT00000005"}


@pytest.mark.db
def test_hybrid_reports_agreement_signal(client: TestClient, hashing) -> None:
    r = client.get("/api/v1/search", params={"q": "sotorasib pancreatic", "mode": "hybrid"})
    top = r.json()["results"][0]
    assert top["trial"]["nct_id"] == "NCT00000001"
    assert "found by both lexical and semantic retrieval" in top["explanation"]["signals"]


@pytest.mark.db
def test_semantic_without_index_is_503(client: TestClient, db: Session, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "embedding_model", "minilm")
    load_page(db, CORPUS[:1], run_id=None, source_version=None)
    r = client.get("/api/v1/search", params={"q": "cancer", "mode": "semantic"})
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "semantic_index_missing"


@pytest.mark.db
def test_model_param_selects_and_validates(client: TestClient, hashing) -> None:
    ok = client.get(
        "/api/v1/search", params={"q": "pancreatic", "mode": "semantic", "model": "hashing"}
    )
    assert ok.status_code == 200
    assert ok.json()["total"] > 0
    unknown = client.get("/api/v1/search", params={"q": "x", "mode": "hybrid", "model": "nope"})
    assert unknown.status_code == 422
    missing = client.get("/api/v1/search", params={"q": "x", "mode": "semantic", "model": "minilm"})
    assert missing.status_code == 503  # known model, but no embeddings in the test DB


@pytest.mark.db
def test_index_can_be_dropped_for_bulk_load_and_rebuilt(
    db: Session, hashing: HashingEncoder
) -> None:
    from app.embeddings.pipeline import drop_hnsw_index, ensure_model, index_name

    model_id = ensure_model(db, hashing.spec)
    exists = text("SELECT to_regclass(:n) IS NOT NULL")
    assert drop_hnsw_index(db, model_id) is True
    assert db.execute(exists, {"n": index_name(model_id)}).scalar_one() is False
    assert drop_hnsw_index(db, model_id) is False  # idempotent
    ensure_hnsw_index(db, model_id, hashing.spec.dimension)
    assert db.execute(exists, {"n": index_name(model_id)}).scalar_one() is True
