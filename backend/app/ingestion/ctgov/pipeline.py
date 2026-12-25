"""Run orchestration: profiles -> paginated fetch -> page loads, with durable checkpoints.

Guarantees
- Each page and the run checkpoint commit in the same transaction, so a crash after commit
  never re-loads, and a crash before commit re-loads that page idempotently.
- ``resume`` continues a failed/interrupted run from its last committed page token. If the
  registry rejects the saved token (HTTP 400), the current query restarts from page 1; hash
  checks make the re-scan cheap.
- A PostgreSQL advisory lock prevents two concurrent runs for the same source.
- Incremental runs fetch only studies whose LastUpdatePostDate >= (watermark - overlap).
"""

import logging
import time
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from app.ingestion.ctgov.client import CTGovClient, InvalidPageToken
from app.ingestion.ctgov.loader import PageStats, load_page
from app.ingestion.ctgov.profiles import PROFILES
from app.models import DataSource, IngestionRun

log = logging.getLogger(__name__)
SOURCE_KEY = "ctgov"
ADVISORY_LOCK_KEY = 7_312_001  # arbitrary constant, one per source
INCREMENTAL_OVERLAP_DAYS = 1


class RunLocked(RuntimeError):
    pass


def _merge_stats(total: dict[str, Any], page: PageStats) -> None:
    for k, v in page.as_dict().items():
        total[k] = total.get(k, 0) + v
    for k, v in page.warnings.items():
        total.setdefault("warnings", {})[k] = total.get("warnings", {}).get(k, 0) + v
    errs = total.setdefault("errors", [])
    errs.extend(page.errors[: max(0, 50 - len(errs))])


def _source_id(session: Session) -> int:
    sid = session.execute(select(DataSource.id).where(DataSource.key == SOURCE_KEY)).scalar()
    if sid is None:
        raise RuntimeError("data_sources row 'ctgov' missing; run migrations")
    return sid


def last_successful_watermark(session: Session) -> str | None:
    return session.execute(
        select(IngestionRun.watermark)
        .join(DataSource, DataSource.id == IngestionRun.source_id)
        .where(
            DataSource.key == SOURCE_KEY,
            IngestionRun.status == "succeeded",
            IngestionRun.watermark.is_not(None),
        )
        .order_by(IngestionRun.watermark.desc())
        .limit(1)
    ).scalar()


def build_queries(
    mode: str, session: Session, *, limit: int | None = None, since: date | None = None
) -> list[dict[str, Any]]:
    if mode == "incremental":
        if since is None:
            wm = last_successful_watermark(session)
            if wm is None:
                raise RuntimeError(
                    "no successful run with a watermark; run 'ingest dev' or 'full' first"
                )
            since = date.fromisoformat(wm) - timedelta(days=INCREMENTAL_OVERLAP_DAYS)
        base = PROFILES["full"]
        out = []
        for q in base:
            params = dict(q["params"])
            window = f"AREA[LastUpdatePostDate]RANGE[{since.isoformat()},MAX]"
            adv = params.get("filter.advanced")
            params["filter.advanced"] = f"({adv}) AND {window}" if adv else window
            out.append({"params": params, "max_studies": limit})
        return out
    queries = [dict(q) for q in PROFILES[mode]]
    if limit is not None:
        for q in queries:
            q["max_studies"] = min(q["max_studies"] or limit, limit)
    return queries


class CTGovPipeline:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        client: CTGovClient,
        *,
        page_size: int = 1000,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.session_factory = session_factory
        self.client = client
        self.page_size = page_size
        self.clock = clock

    # -- public entry points -------------------------------------------------
    def start(self, mode: str, *, limit: int | None = None, since: date | None = None) -> int:
        with self.session_factory() as s, s.begin():
            queries = build_queries(mode, s, limit=limit, since=since)
            run = IngestionRun(
                source_id=_source_id(s),
                mode=mode,
                status="running",
                params={"queries": queries, "page_size": self.page_size},
                checkpoint={
                    "query_index": 0,
                    "page_token": None,
                    "pages": 0,
                    "fetched_in_query": 0,
                },
                stats={},
            )
            s.add(run)
            s.flush()
            run_id = run.id
        self._execute(run_id)
        return run_id

    def resume(self, run_id: int | None = None) -> int:
        with self.session_factory() as s:
            q = (
                select(IngestionRun)
                .join(DataSource)
                .where(DataSource.key == SOURCE_KEY, IngestionRun.status.in_(["failed", "running"]))
            )
            if run_id is not None:
                q = q.where(IngestionRun.id == run_id)
            run = s.execute(q.order_by(IngestionRun.id.desc()).limit(1)).scalar()
            if run is None:
                raise RuntimeError("no failed or interrupted run to resume")
            rid = run.id
        self._execute(rid)
        return rid

    # -- core loop -------------------------------------------------------------
    def _execute(self, run_id: int) -> None:
        lock_session = self.session_factory()
        got = lock_session.execute(
            text("SELECT pg_try_advisory_lock(:k)"), {"k": ADVISORY_LOCK_KEY}
        ).scalar()
        # Session-level advisory locks outlive the transaction: end it now so this connection
        # is not "idle in transaction" (holding back vacuum) for the whole run.
        lock_session.commit()
        if not got:
            lock_session.close()
            raise RunLocked("another ClinicalTrials.gov ingestion run is in progress")
        started = self.clock()
        try:
            source_version = self.client.data_version()
            self._set(run_id, status="running", error=None)
            self._loop(run_id, source_version)
            self._finish(run_id, "succeeded", None, started)
        except BaseException as exc:  # includes KeyboardInterrupt: record, then re-raise
            self._finish(run_id, "failed", f"{type(exc).__name__}: {exc}", started)
            raise
        finally:
            lock_session.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": ADVISORY_LOCK_KEY})
            lock_session.commit()
            lock_session.close()

    def _loop(self, run_id: int, source_version: str | None) -> None:
        with self.session_factory() as s:
            run = s.get(IngestionRun, run_id)
            assert run is not None
            queries: list[dict[str, Any]] = run.params["queries"]
            cp = dict(run.checkpoint)

        for qi in range(cp["query_index"], len(queries)):
            q = queries[qi]
            token = cp["page_token"] if qi == cp["query_index"] else None
            fetched = cp["fetched_in_query"] if qi == cp["query_index"] else 0
            cap = q.get("max_studies")
            log.info(
                "ctgov_query_start",
                extra={
                    "fields": {
                        "run": run_id,
                        "query_index": qi,
                        "params": q["params"],
                        "resume_token": bool(token),
                    }
                },
            )
            while cap is None or fetched < cap:
                size = self.page_size if cap is None else min(self.page_size, cap - fetched)
                try:
                    page = self.client.fetch_page(q["params"], size, token)
                except InvalidPageToken:
                    log.warning(
                        "ctgov_token_rejected_restarting_query",
                        extra={"fields": {"run": run_id, "query_index": qi}},
                    )
                    token, fetched = None, 0
                    continue
                studies = page.studies[:size]
                with self.session_factory() as s, s.begin():
                    stats = load_page(s, studies, run_id=run_id, source_version=source_version)
                    run = s.get(IngestionRun, run_id, with_for_update=True)
                    assert run is not None
                    total = dict(run.stats)
                    _merge_stats(total, stats)
                    total["pages"] = total.get("pages", 0) + 1
                    if page.total_count is not None:
                        total.setdefault("query_totals", {})[str(qi)] = page.total_count
                    run.stats = total
                    if stats.max_last_update and (
                        run.watermark is None or stats.max_last_update.isoformat() > run.watermark
                    ):
                        run.watermark = stats.max_last_update.isoformat()
                    fetched += len(studies)
                    done_query = not page.next_token or (cap is not None and fetched >= cap)
                    run.checkpoint = (
                        {
                            "query_index": qi + 1,
                            "page_token": None,
                            "pages": total["pages"],
                            "fetched_in_query": 0,
                        }
                        if done_query
                        else {
                            "query_index": qi,
                            "page_token": page.next_token,
                            "pages": total["pages"],
                            "fetched_in_query": fetched,
                        }
                    )
                log.info(
                    "ctgov_page_loaded",
                    extra={
                        "fields": {
                            "run": run_id,
                            "query_index": qi,
                            "fetched": fetched,
                            **stats.as_dict(),
                        }
                    },
                )
                if done_query:
                    break
                token = page.next_token
            cp = {"query_index": qi + 1, "page_token": None, "fetched_in_query": 0}

    def _set(self, run_id: int, **values: Any) -> None:
        with self.session_factory() as s, s.begin():
            run = s.get(IngestionRun, run_id)
            assert run is not None
            for k, v in values.items():
                setattr(run, k, v)

    def _finish(self, run_id: int, status: str, error: str | None, started: float) -> None:
        with self.session_factory() as s, s.begin():
            run = s.get(IngestionRun, run_id)
            assert run is not None
            run.status = status
            run.error = error
            run.finished_at = datetime.now(UTC)
            stats = dict(run.stats)
            elapsed = self.clock() - started
            stats["elapsed_s"] = round(stats.get("elapsed_s", 0) + elapsed, 2)
            stats["http_requests"] = self.client.http.request_count
            stats["http_retries"] = self.client.http.retry_count
            received = stats.get("received", 0)
            stats["throughput_studies_per_s"] = (
                round(received / stats["elapsed_s"], 1) if stats["elapsed_s"] else None
            )
            run.stats = stats
        log.info(
            "ctgov_run_finished",
            extra={"fields": {"run": run_id, "status": status, "error": error}},
        )
