"""Idempotent, change-aware loading of a page of studies.

For each page (one transaction, together with the run checkpoint):
1. strip contact PII, hash, validate; invalid records are counted and reported, not fatal;
2. de-duplicate within the page by NCT id (latest ``LastUpdatePostDate`` wins);
3. skip studies whose content hash is unchanged;
4. upsert organizations and trials (``INSERT .. ON CONFLICT DO UPDATE``);
5. replace child rows of changed trials; upsert the raw source record.

Re-running the same page therefore produces identical database state.
"""

import logging
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from pydantic import ValidationError
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.ingestion.ctgov.normalize import (
    NormalizedTrial,
    content_hash,
    normalize_study,
    parse_partial_date,
    strip_pii,
)
from app.ingestion.ctgov.schema import Study
from app.models import (
    Organization,
    Trial,
    TrialCondition,
    TrialIntervention,
    TrialLocation,
    TrialMeshTerm,
    TrialOutcome,
    TrialReference,
    TrialSourceRecord,
    TrialSponsor,
)

log = logging.getLogger(__name__)
CHILD_TABLES = (
    TrialSponsor,
    TrialCondition,
    TrialIntervention,
    TrialMeshTerm,
    TrialLocation,
    TrialOutcome,
    TrialReference,
)
MAX_REPORTED_ERRORS = 50


@dataclass
class PageStats:
    received: int = 0
    valid: int = 0
    rejected: int = 0
    duplicates_in_page: int = 0
    unchanged: int = 0
    inserted: int = 0
    updated: int = 0
    max_last_update: date | None = None
    errors: list[dict[str, str]] = field(default_factory=list)
    warnings: dict[str, int] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "received": self.received,
            "valid": self.valid,
            "rejected": self.rejected,
            "duplicates_in_page": self.duplicates_in_page,
            "unchanged": self.unchanged,
            "inserted": self.inserted,
            "updated": self.updated,
        }


def _nct_of(raw: Any) -> str:
    try:
        return str(raw["protocolSection"]["identificationModule"]["nctId"])
    except (KeyError, TypeError):
        return "<unknown>"


def prepare_page(
    raw_studies: list[Any], stats: PageStats
) -> dict[str, tuple[NormalizedTrial, dict[str, Any]]]:
    """Validate + normalize; returns {nct_id: (normalized, stripped_payload)}."""
    prepared: dict[str, tuple[NormalizedTrial, dict[str, Any]]] = {}
    for raw in raw_studies:
        stats.received += 1
        if not isinstance(raw, dict):
            stats.rejected += 1
            stats.errors.append({"nct_id": "<unknown>", "error": "payload is not an object"})
            continue
        payload = strip_pii(raw)
        try:
            study = Study.model_validate(payload)
        except ValidationError as exc:
            stats.rejected += 1
            if len(stats.errors) < MAX_REPORTED_ERRORS:
                first = exc.errors()[0]
                stats.errors.append(
                    {
                        "nct_id": _nct_of(raw),
                        "error": f"{'.'.join(map(str, first['loc']))}: {first['msg']}",
                    }
                )
            continue
        norm = normalize_study(study, content_hash_value=content_hash(payload))
        stats.valid += 1
        for w in norm.warnings:
            stats.warnings[w] = stats.warnings.get(w, 0) + 1
        existing = prepared.get(norm.nct_id)
        if existing is not None:
            stats.duplicates_in_page += 1
            prev = existing[0].trial["last_update_posted_date"] or date.min
            if (norm.trial["last_update_posted_date"] or date.min) < prev:
                continue
        prepared[norm.nct_id] = (norm, payload)
    return prepared


def load_page(
    session: Session, raw_studies: list[Any], *, run_id: int | None, source_version: str | None
) -> PageStats:
    stats = PageStats()
    prepared = prepare_page(raw_studies, stats)
    if not prepared:
        return stats

    for norm, _ in prepared.values():
        lu = norm.trial["last_update_posted_date"]
        if lu and (stats.max_last_update is None or lu > stats.max_last_update):
            stats.max_last_update = lu

    existing = dict(
        session.execute(
            select(Trial.nct_id, Trial.content_hash).where(Trial.nct_id.in_(list(prepared)))
        ).all()
    )
    changed = {
        nct: item
        for nct, item in prepared.items()
        if existing.get(nct) != item[0].trial["content_hash"]
    }
    stats.unchanged = len(prepared) - len(changed)
    stats.inserted = sum(1 for nct in changed if nct not in existing)
    stats.updated = len(changed) - stats.inserted
    if not changed:
        return stats

    org_ids = _upsert_organizations(session, [n for n, _ in changed.values()])
    ids = sorted(changed)

    trial_rows = []
    for nct in ids:
        norm = changed[nct][0]
        lead = next((s for s in norm.sponsors if s["role"] == "lead"), None)
        trial_rows.append(
            {
                **norm.trial,
                "lead_sponsor_id": org_ids[lead["name_norm"]] if lead else None,
                "last_ingestion_run_id": run_id,
            }
        )
    stmt = pg_insert(Trial)
    update_cols = {
        c.name: stmt.excluded[c.name]
        for c in Trial.__table__.columns
        if c.name not in ("nct_id", "created_at", "search_vector")
    }
    update_cols["updated_at"] = func.now()
    session.execute(
        stmt.on_conflict_do_update(index_elements=["nct_id"], set_=update_cols), trial_rows
    )

    # Replace child collections of changed trials.
    for table in CHILD_TABLES:
        session.execute(delete(table).where(table.nct_id.in_(ids)))
    children: dict[Any, list[dict[str, Any]]] = {t: [] for t in CHILD_TABLES}
    for nct in ids:
        norm = changed[nct][0]
        children[TrialSponsor] += [
            {"nct_id": nct, "organization_id": org_ids[s["name_norm"]], "role": s["role"]}
            for s in norm.sponsors
        ]
        children[TrialCondition] += norm.conditions
        children[TrialIntervention] += norm.interventions
        children[TrialMeshTerm] += norm.mesh_terms
        children[TrialLocation] += norm.locations
        children[TrialOutcome] += norm.outcomes
        children[TrialReference] += norm.references
    for table, rows in children.items():
        if rows:
            session.execute(pg_insert(table), rows)

    src = pg_insert(TrialSourceRecord)
    session.execute(
        src.on_conflict_do_update(
            index_elements=["nct_id"],
            set_={
                "payload": src.excluded.payload,
                "content_hash": src.excluded.content_hash,
                "source_version": src.excluded.source_version,
                "fetched_at": func.now(),
                "ingestion_run_id": src.excluded.ingestion_run_id,
            },
        ),
        [
            {
                "nct_id": nct,
                "payload": changed[nct][1],
                "content_hash": changed[nct][0].trial["content_hash"],
                "source_version": source_version,
                "ingestion_run_id": run_id,
            }
            for nct in ids
        ],
    )
    return stats


def _upsert_organizations(session: Session, trials: list[NormalizedTrial]) -> dict[str, int]:
    orgs: dict[str, dict[str, Any]] = {}
    for norm in trials:
        for s in norm.sponsors:
            orgs.setdefault(
                s["name_norm"],
                {"name": s["name"], "name_norm": s["name_norm"], "org_class": s["org_class"]},
            )
    if not orgs:
        return {}
    ins = pg_insert(Organization)
    upsert = ins.on_conflict_do_update(
        index_elements=["name_norm"],
        set_={"org_class": func.coalesce(ins.excluded.org_class, Organization.org_class)},
    ).returning(Organization.id, Organization.name_norm)
    rows = session.execute(upsert, [orgs[k] for k in sorted(orgs)])
    return {name_norm: oid for oid, name_norm in rows}


__all__ = ["PageStats", "load_page", "parse_partial_date", "prepare_page"]
