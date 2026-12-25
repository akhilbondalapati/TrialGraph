"""Database integration tests for the ClinicalTrials.gov loader and pipeline.

A fake registry (httpx.MockTransport) serves fixture studies with token pagination, so the
tests exercise real SQL (upserts, triggers, checkpoints) without network access.
"""

import copy
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.ingestion.ctgov.client import CTGovClient
from app.ingestion.ctgov.loader import load_page
from app.ingestion.ctgov.pipeline import ADVISORY_LOCK_KEY, CTGovPipeline, RunLocked
from app.ingestion.http import RetryingClient, SourceHTTPError
from app.models import IngestionRun, Trial, TrialCondition, TrialIntervention, TrialSourceRecord

pytestmark = pytest.mark.db
FIXTURES = Path(__file__).parent / "fixtures" / "ctgov"
BASE = [json.loads(p.read_text()) for p in sorted(FIXTURES.glob("NCT*.json"))]


def make_corpus(n: int) -> list[dict]:
    """n studies cloned from the real fixtures with distinct synthetic NCT ids."""
    out = []
    for i in range(n):
        s = copy.deepcopy(BASE[i % len(BASE)])
        s["protocolSection"]["identificationModule"]["nctId"] = f"NCT9{i:07d}"
        out.append(s)
    return out


class FakeRegistry:
    def __init__(self, corpus: list[dict]):
        self.corpus = corpus
        self.fail_tokens: set[str] = set()
        self.reject_tokens: set[str] = set()
        self.reject_once: set[str] = set()
        self.requests: list[dict] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        url = urlsplit(str(request.url))
        if url.path.endswith("/version"):
            return httpx.Response(200, json={"apiVersion": "2.0.5", "dataTimestamp": "2026-12-22"})
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        self.requests.append(q)
        token = q.get("pageToken")
        if token in self.fail_tokens:
            return httpx.Response(503)
        if token in self.reject_once:
            self.reject_once.discard(token)
            return httpx.Response(400, text="Incorrect pageToken format")
        if token in self.reject_tokens:
            return httpx.Response(400, text="Incorrect pageToken format")
        start = int(token[1:]) if token else 0
        size = int(q["pageSize"])
        page = self.corpus[start : start + size]
        body: dict = {"studies": page}
        if start + size < len(self.corpus):
            body["nextPageToken"] = f"p{start + size}"
        if not token:
            body["totalCount"] = len(self.corpus)
        return httpx.Response(200, json=body)


@pytest.fixture
def factory(db: Session) -> sessionmaker[Session]:
    return sessionmaker(
        bind=db.connection(), join_transaction_mode="create_savepoint", expire_on_commit=False
    )


def make_pipeline(factory, registry: FakeRegistry, page_size: int = 2) -> CTGovPipeline:
    http = RetryingClient(
        "https://fake.test/api/v2",
        requests_per_second=0,
        max_retries=1,
        transport=httpx.MockTransport(registry.handler),
        sleep=lambda s: None,
    )
    return CTGovPipeline(factory, CTGovClient(http), page_size=page_size)


@pytest.fixture
def single_query(monkeypatch):
    monkeypatch.setitem(
        __import__("app.ingestion.ctgov.profiles", fromlist=["PROFILES"]).PROFILES,
        "dev",
        [{"params": {"query.term": "test"}, "max_studies": None}],
    )


def count(db: Session, model) -> int:
    return db.execute(select(func.count()).select_from(model)).scalar_one()


def test_load_page_is_idempotent_and_skips_unchanged(db: Session) -> None:
    studies = make_corpus(3)
    first = load_page(db, studies, run_id=None, source_version="v1")
    assert (first.inserted, first.updated, first.unchanged) == (3, 0, 0)
    snapshot = (count(db, Trial), count(db, TrialCondition), count(db, TrialIntervention))

    second = load_page(db, studies, run_id=None, source_version="v1")
    assert (second.inserted, second.updated, second.unchanged) == (0, 0, 3)
    assert (count(db, Trial), count(db, TrialCondition), count(db, TrialIntervention)) == snapshot


def test_changed_record_replaces_children(db: Session) -> None:
    studies = make_corpus(1)
    load_page(db, studies, run_id=None, source_version=None)
    changed = copy.deepcopy(studies[0])
    changed["protocolSection"]["conditionsModule"]["conditions"] = ["Only Condition"]
    stats = load_page(db, [changed], run_id=None, source_version=None)
    assert stats.updated == 1
    names = db.execute(select(TrialCondition.name)).scalars().all()
    assert names == ["Only Condition"]


def test_duplicates_within_page_keep_latest_update(db: Session) -> None:
    old = make_corpus(1)[0]
    new = copy.deepcopy(old)
    old["protocolSection"]["statusModule"]["lastUpdatePostDateStruct"]["date"] = "2001-01-01"
    new["protocolSection"]["statusModule"]["lastUpdatePostDateStruct"]["date"] = "2026-01-01"
    new["protocolSection"]["identificationModule"]["briefTitle"] = "Newest title"
    stats = load_page(db, [new, old], run_id=None, source_version=None)
    assert stats.duplicates_in_page == 1
    assert (
        db.get(Trial, new["protocolSection"]["identificationModule"]["nctId"]).brief_title
        == "Newest title"
    )


def test_invalid_records_are_rejected_not_fatal(db: Session) -> None:
    good = make_corpus(2)
    bad = copy.deepcopy(good[0])
    bad["protocolSection"]["identificationModule"]["nctId"] = "not-an-id"
    stats = load_page(db, [*good, bad, "garbage"], run_id=None, source_version=None)
    assert stats.valid == 2
    assert stats.rejected == 2
    assert stats.errors[0]["nct_id"] == "not-an-id"
    assert count(db, Trial) == 2


def test_search_vector_trigger_weights_title(db: Session) -> None:
    load_page(db, make_corpus(3), run_id=None, source_version=None)
    rows = (
        db.execute(
            text(
                "SELECT nct_id FROM trials "
                "WHERE search_vector @@ to_tsquery('english', 'sotorasib')"
            )
        )
        .scalars()
        .all()
    )
    assert rows, "intervention names are indexed"
    assert db.execute(text("SELECT count(*) FROM trials WHERE search_vector IS NULL")).scalar() == 0


def test_raw_payload_retained_without_pii(db: Session) -> None:
    studies = make_corpus(1)
    studies[0]["protocolSection"]["contactsLocationsModule"]["centralContacts"] = [
        {"name": "Dr X", "email": "x@example.org"}
    ]
    load_page(db, studies, run_id=None, source_version="v1")
    rec = db.execute(select(TrialSourceRecord)).scalar_one()
    assert "example.org" not in json.dumps(rec.payload)
    assert rec.content_hash == db.get(Trial, rec.nct_id).content_hash


def test_full_run_paginates_and_records_stats(db: Session, factory, single_query) -> None:
    registry = FakeRegistry(make_corpus(7))
    run_id = make_pipeline(factory, registry, page_size=3).start("dev")
    run = db.get(IngestionRun, run_id)
    db.refresh(run)
    assert run.status == "succeeded"
    assert run.stats["inserted"] == 7
    assert run.stats["pages"] == 3
    assert run.watermark is not None
    assert count(db, Trial) == 7
    assert {r.get("fields") for r in registry.requests} == {
        "protocolSection,derivedSection,hasResults"
    }


def test_failed_run_resumes_from_checkpoint(db: Session, factory, single_query) -> None:
    registry = FakeRegistry(make_corpus(6))
    registry.fail_tokens = {"p4"}
    pipeline = make_pipeline(factory, registry, page_size=2)
    with pytest.raises(SourceHTTPError):
        pipeline.start("dev")
    run = db.execute(select(IngestionRun).order_by(IngestionRun.id.desc())).scalars().first()
    db.refresh(run)
    assert run.status == "failed"
    assert run.checkpoint["page_token"] == "p4"
    assert count(db, Trial) == 4

    registry.fail_tokens = set()
    n_before = len(registry.requests)
    pipeline.resume()
    db.refresh(run)
    assert run.status == "succeeded"
    assert count(db, Trial) == 6
    resumed = registry.requests[n_before:]
    assert resumed[0].get("pageToken") == "p4", "resume continues from the saved token"
    assert run.stats["inserted"] == 6


def test_rejected_token_restarts_query(db: Session, factory, single_query) -> None:
    registry = FakeRegistry(make_corpus(4))
    registry.fail_tokens = {"p2"}
    pipeline = make_pipeline(factory, registry, page_size=2)
    with pytest.raises(SourceHTTPError):
        pipeline.start("dev")
    # The registry now rejects the saved token once (e.g. it expired): the query restarts
    # from page 1, whose records are unchanged and skipped by hash.
    registry.fail_tokens = set()
    registry.reject_once = {"p2"}
    pipeline.resume()
    run = db.execute(select(IngestionRun).order_by(IngestionRun.id.desc())).scalars().first()
    db.refresh(run)
    assert run.status == "succeeded"
    assert run.stats["unchanged"] == 2
    assert count(db, Trial) == 4


def test_concurrent_run_is_refused(engine, factory, single_query) -> None:
    registry = FakeRegistry(make_corpus(2))
    with engine.connect() as other:
        other.execute(text("SELECT pg_advisory_lock(:k)"), {"k": ADVISORY_LOCK_KEY})
        try:
            with pytest.raises(RunLocked):
                make_pipeline(factory, registry).start("dev")
        finally:
            other.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": ADVISORY_LOCK_KEY})


def test_incremental_uses_watermark_window(db: Session, factory, single_query) -> None:
    registry = FakeRegistry(make_corpus(2))
    make_pipeline(factory, registry).start("dev")
    registry.requests.clear()
    make_pipeline(factory, registry).start("incremental")
    adv = registry.requests[0]["filter.advanced"]
    assert "AREA[LastUpdatePostDate]RANGE[" in adv
    assert "AREA[StudyType]INTERVENTIONAL" in adv


def test_quality_report_counts(db: Session) -> None:
    from app.ingestion.quality import quality_report, render_markdown

    load_page(db, make_corpus(3), run_id=None, source_version=None)
    report = quality_report(db)
    assert report["checks"]["trials"]["count"] == 3
    assert report["checks"]["raw_records_missing"]["count"] == 0
    assert report["checks"]["locations_without_geo"]["pct"] <= 100
    assert "| trials | 3 |" in render_markdown(report)
