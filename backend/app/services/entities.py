"""Entity and publication read models (M7)."""

from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.errors import not_found
from app.core.text import normalize_name
from app.schemas.entity import (
    AliasOut,
    EntityDetail,
    EntityLinkOut,
    EntityPublication,
    EntityPublicationsResponse,
    EntityRef,
    EntitySearchHit,
    EntityTrial,
    EntityTrialsResponse,
    PublicationDetail,
    PublicationOut,
    SourceOut,
    TrialEntitiesResponse,
    TrialEntity,
)
from app.schemas.graph import node_source_url
from app.services.trials import get_summaries

ALIAS_KIND_ORDER = ["name", "symbol", "trade_name", "synonym", "mesh_term"]


def _ref(entity_type: str, canonical_id: str, name: str) -> EntityRef:
    key = f"{entity_type}:{canonical_id}"
    return EntityRef(
        key=key,
        type=entity_type,
        canonical_id=canonical_id,
        name=name,
        source_url=node_source_url(key),
    )


def _like_prefix(qn: str) -> str:
    return qn.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


SEARCH_SQL = """
WITH c AS (
    SELECT e.id AS entity_id, e.canonical_id AS matched, 'identifier' AS kind,
           0 AS tier, 1.0::real AS sim
    FROM entities e WHERE upper(e.canonical_id) = upper(:raw)
    UNION ALL
    SELECT x.entity_id, x.xref, 'identifier', 0, 1.0::real
    FROM entity_xrefs x WHERE upper(x.xref) = upper(:raw)
    UNION ALL
    SELECT a.entity_id, a.alias, a.kind,
           CASE WHEN a.alias_norm = :qn THEN 1
                WHEN a.alias_norm LIKE :pre ESCAPE '\\' THEN 2 ELSE 3 END,
           similarity(a.alias_norm, :qn)
    FROM entity_aliases a
    WHERE a.alias_norm = :qn OR a.alias_norm LIKE :pre ESCAPE '\\'
       OR (a.alias_norm % :qn AND similarity(a.alias_norm, :qn) >= :min_sim)
    UNION ALL
    SELECT e.id, e.name, 'name',
           CASE WHEN lower(e.name) = :qn THEN 1
                WHEN lower(e.name) LIKE :pre ESCAPE '\\' THEN 2 ELSE 3 END,
           similarity(lower(e.name), :qn)
    FROM entities e
    WHERE lower(e.name) = :qn OR lower(e.name) LIKE :pre ESCAPE '\\'
       OR (e.name % :qn AND similarity(lower(e.name), :qn) >= :min_sim)
),
best AS (
    SELECT DISTINCT ON (entity_id) entity_id, matched, kind, tier, sim
    FROM c ORDER BY entity_id, tier, sim DESC, matched
)
SELECT b.matched, b.kind, b.tier, b.sim, e.entity_type, e.canonical_id, e.name,
       (SELECT count(DISTINCT l.nct_id) FROM trial_entity_links l
        WHERE l.entity_id = e.id) AS trial_count
FROM best b JOIN entities e ON e.id = b.entity_id
WHERE cardinality(CAST(:types AS text[])) = 0 OR e.entity_type = ANY(CAST(:types AS text[]))
ORDER BY b.tier, b.sim DESC, trial_count DESC, e.id
LIMIT :lim
"""

TIER_NAMES = {0: "exact", 1: "exact", 2: "prefix", 3: "fuzzy"}
# pg_trgm's default 0.3 admits noise such as "100%_x" -> "E 100"; 0.4 keeps typo matches
# like "pembrolizumb" -> pembrolizumab.
FUZZY_MIN_SIMILARITY = 0.4


def search_entities(
    session: Session, q: str, types: list[str], limit: int
) -> list[EntitySearchHit]:
    """Identifier, then exact alias, then prefix, then trigram matches; ties by trial count."""
    qn = normalize_name(q)
    if not qn:
        return []
    rows = session.execute(
        text(SEARCH_SQL),
        {
            "raw": q.strip(),
            "qn": qn,
            "pre": _like_prefix(qn),
            "types": types,
            "lim": limit,
            "min_sim": FUZZY_MIN_SIMILARITY,
        },
    ).mappings()
    out = []
    for r in rows:
        ref = _ref(r["entity_type"], r["canonical_id"], r["name"])
        out.append(
            EntitySearchHit(
                **ref.model_dump(),
                matched=r["matched"],
                match_kind=r["kind"],
                match=TIER_NAMES[r["tier"]],
                similarity=round(float(r["sim"]), 3),
                trial_count=r["trial_count"],
            )
        )
    return out


def _entity_row(session: Session, entity_type: str, canonical_id: str) -> dict[str, Any]:
    row = (
        session.execute(
            text(
                "SELECT e.*, ds.key AS ds_key, ds.name AS ds_name, ds.url AS ds_url, "
                "ds.license AS ds_license FROM entities e "
                "JOIN data_sources ds ON ds.id = e.source_id "
                "WHERE e.entity_type = :t AND e.canonical_id = :c"
            ),
            {"t": entity_type, "c": canonical_id},
        )
        .mappings()
        .first()
    )
    if row is None:
        raise not_found("entity", f"{entity_type}:{canonical_id}")
    return dict(row)


def entity_detail(session: Session, entity_type: str, canonical_id: str) -> EntityDetail:
    e = _entity_row(session, entity_type, canonical_id)
    aliases = session.execute(
        text("SELECT alias, kind, source FROM entity_aliases WHERE entity_id = :i"),
        {"i": e["id"]},
    ).all()
    order = {k: n for n, k in enumerate(ALIAS_KIND_ORDER)}
    seen: set[tuple[str, str]] = set()
    alias_out = []
    for a in sorted(aliases, key=lambda a: (order.get(a.kind, 99), a.alias.casefold())):
        if (a.alias.casefold(), a.kind) in seen:
            continue
        seen.add((a.alias.casefold(), a.kind))
        alias_out.append(AliasOut(alias=a.alias, kind=a.kind, source=a.source))
    xrefs = (
        session.execute(
            text("SELECT xref FROM entity_xrefs WHERE entity_id = :i ORDER BY xref"),
            {"i": e["id"]},
        )
        .scalars()
        .all()
    )
    roles: dict[str, int] = dict(
        session.execute(
            text(
                "SELECT role, count(*) FROM trial_entity_links WHERE entity_id = :i GROUP BY role"
            ),
            {"i": e["id"]},
        ).all()
    )
    pubs = session.execute(
        text("SELECT count(*) FROM publication_entity_links WHERE entity_id = :i"),
        {"i": e["id"]},
    ).scalar_one()
    rels: dict[str, int] = dict(
        session.execute(
            text(
                "SELECT predicate, count(*) FROM entity_relations "
                "WHERE subject_id = :i OR object_id = :i GROUP BY predicate"
            ),
            {"i": e["id"]},
        ).all()
    )
    key = f"{entity_type}:{canonical_id}"
    degree = session.execute(
        text("SELECT degree FROM graph_nodes WHERE key = :k"), {"k": key}
    ).scalar_one_or_none()
    return EntityDetail(
        **_ref(entity_type, canonical_id, e["name"]).model_dump(),
        description=e["description"],
        attributes=e["attributes"] or {},
        aliases=alias_out,
        xrefs=list(xrefs),
        source=SourceOut(
            key=e["ds_key"],
            name=e["ds_name"],
            url=e["ds_url"],
            license=e["ds_license"],
            release=e["source_release"],
        ),
        trial_links={k: int(v) for k, v in roles.items()},
        publication_count=int(pubs),
        relation_counts={k: int(v) for k, v in rels.items()},
        graph_degree=int(degree or 0),
    )


def entity_trials(
    session: Session,
    entity_type: str,
    canonical_id: str,
    role: str | None,
    page: int,
    page_size: int,
) -> EntityTrialsResponse:
    e = _entity_row(session, entity_type, canonical_id)
    params: dict[str, Any] = {"i": e["id"], "role": role}
    where = "l.entity_id = :i AND (CAST(:role AS text) IS NULL OR l.role = :role)"
    total = session.execute(
        text(f"SELECT count(*) FROM trial_entity_links l WHERE {where}"),  # noqa: S608
        params,
    ).scalar_one()
    result = session.execute(
        text(
            "SELECT l.nct_id, l.role, l.method, l.confidence, l.source_field, l.source_value "  # noqa: S608
            f"FROM trial_entity_links l JOIN trials t ON t.nct_id = l.nct_id WHERE {where} "
            "ORDER BY l.confidence DESC, t.last_update_posted_date DESC NULLS LAST, l.nct_id "
            "LIMIT :lim OFFSET :off"
        ),
        {**params, "lim": page_size, "off": (page - 1) * page_size},
    ).mappings()
    rows = list(result)
    summaries = get_summaries(session, [r["nct_id"] for r in rows])
    return EntityTrialsResponse(
        entity=_ref(entity_type, canonical_id, e["name"]),
        total=int(total),
        page=page,
        page_size=page_size,
        items=[
            EntityTrial(
                trial=summaries[r["nct_id"]],
                link=EntityLinkOut(
                    role=r["role"],
                    method=r["method"],
                    confidence=r["confidence"],
                    source_field=r["source_field"],
                    source_value=r["source_value"],
                ),
            )
            for r in rows
            if r["nct_id"] in summaries
        ],
    )


def _publication_out(r: Any) -> PublicationOut:
    return PublicationOut(
        pmid=r["pmid"],
        title=r["title"],
        journal=r["journal"],
        pub_year=r["pub_year"],
        pub_date=r["pub_date"],
        doi=r["doi"],
        pmcid=r["pmcid"],
        publication_types=r["publication_types"] or [],
        source_url=f"https://pubmed.ncbi.nlm.nih.gov/{r['pmid']}/",
    )


def entity_publications(
    session: Session, entity_type: str, canonical_id: str, page: int, page_size: int
) -> EntityPublicationsResponse:
    e = _entity_row(session, entity_type, canonical_id)
    total = session.execute(
        text("SELECT count(*) FROM publication_entity_links WHERE entity_id = :i"),
        {"i": e["id"]},
    ).scalar_one()
    rows = session.execute(
        text(
            "SELECT p.*, pl.mesh_ui, pl.major_topic FROM publication_entity_links pl "
            "JOIN publications p ON p.pmid = pl.pmid WHERE pl.entity_id = :i "
            "ORDER BY pl.major_topic DESC, p.pub_year DESC NULLS LAST, p.pmid DESC "
            "LIMIT :lim OFFSET :off"
        ),
        {"i": e["id"], "lim": page_size, "off": (page - 1) * page_size},
    ).mappings()
    return EntityPublicationsResponse(
        entity=_ref(entity_type, canonical_id, e["name"]),
        total=int(total),
        page=page,
        page_size=page_size,
        items=[
            EntityPublication(
                publication=_publication_out(r), mesh_ui=r["mesh_ui"], major_topic=r["major_topic"]
            )
            for r in rows
        ],
    )


def trial_entities(session: Session, nct_id: str) -> TrialEntitiesResponse:
    nct_id = nct_id.upper()
    exists = session.execute(
        text("SELECT 1 FROM trials WHERE nct_id = :n"), {"n": nct_id}
    ).scalar_one_or_none()
    if exists is None:
        raise not_found("trial", nct_id)
    rows = session.execute(
        text(
            "SELECT e.entity_type, e.canonical_id, e.name, l.role, l.method, l.confidence, "
            "l.source_field, l.source_value FROM trial_entity_links l "
            "JOIN entities e ON e.id = l.entity_id WHERE l.nct_id = :n "
            "ORDER BY CASE l.role WHEN 'condition' THEN 0 WHEN 'intervention' THEN 1 ELSE 2 END, "
            "l.confidence DESC, e.name"
        ),
        {"n": nct_id},
    ).mappings()
    return TrialEntitiesResponse(
        nct_id=nct_id,
        items=[
            TrialEntity(
                entity=_ref(r["entity_type"], r["canonical_id"], r["name"]),
                link=EntityLinkOut(
                    role=r["role"],
                    method=r["method"],
                    confidence=r["confidence"],
                    source_field=r["source_field"],
                    source_value=r["source_value"],
                ),
            )
            for r in rows
        ],
    )


def publication_detail(session: Session, pmid: int) -> PublicationDetail:
    r = (
        session.execute(text("SELECT * FROM publications WHERE pmid = :p"), {"p": pmid})
        .mappings()
        .first()
    )
    if r is None:
        raise not_found("publication", str(pmid))
    trials = (
        session.execute(
            text("SELECT nct_id FROM trial_references WHERE pmid = :p ORDER BY nct_id"),
            {"p": pmid},
        )
        .scalars()
        .all()
    )
    ents = session.execute(
        text(
            "SELECT e.entity_type, e.canonical_id, e.name FROM publication_entity_links pl "
            "JOIN entities e ON e.id = pl.entity_id WHERE pl.pmid = :p "
            "ORDER BY pl.major_topic DESC, e.entity_type, e.name"
        ),
        {"p": pmid},
    ).all()
    base = _publication_out(r)
    return PublicationDetail(
        **base.model_dump(),
        abstract=r["abstract"],
        mesh_headings=r["mesh_headings"] or [],
        cited_by_trials=list(trials),
        entities=[_ref(t, c, n) for t, c, n in ents],
    )
