"""PubMed enrichment via NCBI E-utilities (efetch, XML).

Only PMIDs that trials themselves cite (``trial_references``) are fetched: PubMed is a
literature source here, never a trial registry. Requests are POSTed in batches so the
optional API key never appears in a URL or a log line, and are rate-limited to the NCBI
policy (3 req/s without a key, 10 with one).
"""

import hashlib
import json
import logging
import re
import time
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any
from xml.etree.ElementTree import Element

from defusedxml import ElementTree
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.ingestion.http import RetryingClient
from app.models import DataSource, IngestionRun, Publication, TrialReference

log = logging.getLogger(__name__)

EFETCH_BATCH = 200  # NCBI recommends POST for long id lists; 200 keeps responses ~2-3 MB
_MONTHS = {
    m: i
    for i, m in enumerate(
        ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1
    )
}
_NCT = re.compile(r"^NCT\d{8}$")


def _text(el: Element | None) -> str | None:
    """All text inside an element, inline markup (<i>, <sup>) flattened, whitespace collapsed."""
    if el is None:
        return None
    t = " ".join("".join(el.itertext()).split())
    return t or None


def _month(value: str | None) -> int | None:
    if not value:
        return None
    if value.isdigit():
        m = int(value)
        return m if 1 <= m <= 12 else None
    return _MONTHS.get(value[:3].lower())


def parse_pub_date(article: Element) -> tuple[int | None, date | None]:
    """Year and best-effort date: ArticleDate (electronic), else Journal PubDate.

    Missing month/day default to 1; ``MedlineDate`` strings such as "2005 Nov-Dec" give
    only a year. The year is always the journal's publication year when present.
    """
    pd = article.find("Journal/JournalIssue/PubDate")
    year: int | None = None
    month = day = None
    if pd is not None:
        y = pd.findtext("Year")
        if y and y.isdigit():
            year = int(y)
            month = _month(pd.findtext("Month"))
            d = pd.findtext("Day")
            day = int(d) if d and d.isdigit() else None
        else:
            md = pd.findtext("MedlineDate") or ""
            m = re.match(r"(\d{4})", md)
            year = int(m.group(1)) if m else None
    if year is None:
        ad = article.find("ArticleDate")
        y = ad.findtext("Year") if ad is not None else None
        if y and y.isdigit():
            year = int(y)
            month = _month(ad.findtext("Month")) if ad is not None else None
    if year is None:
        return None, None
    try:
        return year, date(year, month or 1, day or 1)
    except ValueError:
        return year, date(year, month or 1, 1)


def parse_article(el: Element) -> dict[str, Any] | None:
    """One <PubmedArticle> to a dict for ``publications``; None if it has no PMID or title."""
    mc = el.find("MedlineCitation")
    if mc is None:
        return None
    pmid_s = mc.findtext("PMID")
    art = mc.find("Article")
    if not pmid_s or not pmid_s.isdigit() or art is None:
        return None
    title = _text(art.find("ArticleTitle")) or _text(art.find("VernacularTitle"))
    if not title:
        return None
    parts = []
    for ab in art.findall("Abstract/AbstractText"):
        body = _text(ab)
        if not body:
            continue
        label = ab.get("Label")
        parts.append(f"{label}: {body}" if label else body)
    year, pub_date = parse_pub_date(art)
    ids = {
        a.get("IdType"): (a.text or "").strip()
        for a in el.findall("PubmedData/ArticleIdList/ArticleId")
    }
    doi = ids.get("doi") or next(
        ((e.text or "").strip() for e in art.findall("ELocationID") if e.get("EIdType") == "doi"),
        None,
    )
    mesh = []
    for mh in mc.findall("MeshHeadingList/MeshHeading"):
        d = mh.find("DescriptorName")
        if d is None or not d.get("UI"):
            continue
        major = d.get("MajorTopicYN") == "Y" or any(
            q.get("MajorTopicYN") == "Y" for q in mh.findall("QualifierName")
        )
        mesh.append({"ui": d.get("UI"), "name": _text(d), "major": major})
    nct_ids = sorted(
        {
            (acc.text or "").strip().upper()
            for db in art.findall("DataBankList/DataBank")
            if (db.findtext("DataBankName") or "").strip() == "ClinicalTrials.gov"
            for acc in db.findall("AccessionNumberList/AccessionNumber")
            if _NCT.match((acc.text or "").strip().upper())
        }
    )
    rec = {
        "pmid": int(pmid_s),
        "title": title,
        "abstract": "\n".join(parts) or None,
        "journal": _text(art.find("Journal/Title")),
        "pub_year": year,
        "pub_date": pub_date,
        "doi": (doi or None) and doi[:200],
        "pmcid": ids.get("pmc") or None,
        "publication_types": [
            t for t in (_text(p) for p in art.findall("PublicationTypeList/PublicationType")) if t
        ],
        "mesh_headings": mesh,
        "databank_nct_ids": nct_ids,
    }
    rec["content_hash"] = hashlib.sha256(
        json.dumps(rec, default=str, sort_keys=True).encode()
    ).hexdigest()
    return rec


def parse_efetch(xml_bytes: bytes) -> list[dict[str, Any]]:
    root = ElementTree.fromstring(xml_bytes)
    return [r for r in (parse_article(a) for a in root.findall("PubmedArticle")) if r]


class PubMedClient:
    def __init__(self, http: RetryingClient, settings: Settings | None = None):
        self.http = http
        self.s = settings or get_settings()

    def efetch(self, pmids: list[int]) -> list[dict[str, Any]]:
        data: dict[str, str] = {
            "db": "pubmed",
            "id": ",".join(map(str, pmids)),
            "retmode": "xml",
            "tool": self.s.ncbi_tool,
        }
        # Contact email is sent only if the operator configured one explicitly.
        if self.s.ncbi_email:
            data["email"] = self.s.ncbi_email
        if self.s.ncbi_api_key:
            data["api_key"] = self.s.ncbi_api_key.get_secret_value()
        resp = self.http.request("POST", f"{self.s.ncbi_base_url}/efetch.fcgi", data=data)
        return parse_efetch(resp.content)


def make_pubmed_client(settings: Settings | None = None) -> PubMedClient:
    s = settings or get_settings()
    rps = 9.0 if s.ncbi_api_key else 2.8  # stay just under 10 / 3 requests per second
    http = RetryingClient(
        requests_per_second=rps, max_retries=s.http_max_retries, timeout_s=s.http_timeout_s
    )
    return PubMedClient(http, s)


def _batches(items: list[int], n: int) -> Iterator[list[int]]:
    for i in range(0, len(items), n):
        yield items[i : i + n]


@dataclass
class PubMedStats:
    requested: int = 0
    received: int = 0
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    missing: list[int] = field(default_factory=list)  # requested but not returned by efetch
    batches: int = 0
    seconds: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        d = self.__dict__.copy()
        d["missing_count"] = len(self.missing)
        d["missing"] = self.missing[:200]
        return d


def upsert_publications(
    session: Session, recs: Iterable[dict[str, Any]], run_id: int | None, stats: PubMedStats
) -> None:
    recs = list(recs)
    if not recs:
        return
    existing = dict(
        session.execute(
            select(Publication.pmid, Publication.content_hash).where(
                Publication.pmid.in_([r["pmid"] for r in recs])
            )
        ).all()
    )
    changed = []
    for r in recs:
        old = existing.get(r["pmid"])
        if old == r["content_hash"]:
            stats.unchanged += 1
            continue
        if old is None:
            stats.inserted += 1
        else:
            stats.updated += 1
        changed.append({**r, "ingestion_run_id": run_id})
    if changed:
        stmt = insert(Publication).values(changed)
        cols = {c: stmt.excluded[c] for c in changed[0] if c != "pmid"}
        session.execute(
            stmt.on_conflict_do_update(
                index_elements=[Publication.pmid], set_={**cols, "updated_at": text("now()")}
            )
        )


def enrich_publications(
    session: Session, client: PubMedClient, *, refresh: bool = False, limit: int | None = None
) -> IngestionRun:
    """Fetch cited PubMed records. Idempotent: by default only PMIDs not yet stored.

    Each batch is committed with the run's checkpoint, so an interrupted run loses at most
    one batch and a re-run simply picks up the remaining PMIDs.
    """
    source = session.execute(select(DataSource).where(DataSource.key == "pubmed")).scalar_one()
    cited = select(TrialReference.pmid).distinct()
    if not refresh:
        cited = cited.where(~TrialReference.pmid.in_(select(Publication.pmid)))
    pmids = sorted(session.execute(cited).scalars())
    if limit:
        pmids = pmids[:limit]
    run = IngestionRun(
        source_id=source.id,
        mode="enrich",
        status="running",
        params={"refresh": refresh, "limit": limit, "pmids": len(pmids)},
        checkpoint={},
        stats={},
    )
    session.add(run)
    session.commit()
    stats = PubMedStats(requested=len(pmids))
    t0 = time.perf_counter()
    try:
        for batch in _batches(pmids, EFETCH_BATCH):
            recs = client.efetch(batch)
            got = {r["pmid"] for r in recs}
            stats.received += len(recs)
            stats.missing.extend(p for p in batch if p not in got)
            upsert_publications(session, recs, run.id, stats)
            stats.batches += 1
            stats.seconds = round(time.perf_counter() - t0, 2)
            run.checkpoint = {"batches": stats.batches, "last_pmid": batch[-1]}
            run.stats = stats.as_dict()
            session.commit()
            log.info(
                "pubmed_batch",
                extra={"fields": {"run_id": run.id, **run.checkpoint, "received": len(recs)}},
            )
    except Exception as exc:
        session.rollback()
        body = getattr(exc, "body", None)  # SourceHTTPError: keep NCBI's explanation
        detail = f"{type(exc).__name__}: {exc}" + (f" | body: {body}" if body else "")
        run.status, run.error = "failed", detail[:2000]
        run.finished_at = datetime.now(UTC)
        session.commit()
        raise
    run.status, run.finished_at = "succeeded", datetime.now(UTC)
    stats.seconds = round(time.perf_counter() - t0, 2)
    run.stats = stats.as_dict()
    session.commit()
    return run
