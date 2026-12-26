"""Search orchestration: parse -> retrieve (per mode) -> fuse -> paginate -> hydrate -> explain."""

import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models import Trial
from app.schemas.search import (
    Explanation,
    Facets,
    InterpretedConstraint,
    MatchedTerm,
    QueryInterpretation,
    RecognizedEntity,
    SearchMode,
    SearchResponse,
    SearchResult,
)
from app.search import lexical
from app.search.filters import SearchFilters
from app.search.query_parser import ParsedQuery, parse_query

if TYPE_CHECKING:
    from app.search.entities import QueryEntity

POOL_SIZE = 200  # candidates retrieved per retriever before fusion / pagination
RRF_K = 60
# Weight of the entity list relative to the mode's own ranking when fused by rank.
ENTITY_WEIGHT = 1.0


@dataclass
class RankedItem:
    nct_id: str
    score: float
    explanation: Explanation = field(default_factory=Explanation)


_COUNTRY_CACHE: dict[str, tuple[float, list[str]]] = {}
COUNTRY_CACHE_TTL_S = 600


def known_countries(session: Session) -> list[str]:
    """Country gazetteer for the query parser, from the data itself (cached in-process)."""
    hit = _COUNTRY_CACHE.get("countries")
    if hit and time.monotonic() - hit[0] < COUNTRY_CACHE_TTL_S:
        return hit[1]
    rows = sorted(
        session.execute(text("SELECT DISTINCT unnest(countries) FROM trials")).scalars().all()
    )
    _COUNTRY_CACHE["countries"] = (time.monotonic(), rows)
    return rows


def merge_filters(
    explicit: SearchFilters, parsed: ParsedQuery
) -> tuple[SearchFilters, list[InterpretedConstraint]]:
    """Extracted constraints fill fields the caller did not set explicitly."""
    merged = explicit.model_copy(deep=True)
    applied = []
    for ex in parsed.extractions:
        target = {
            "phase": "phases",
            "status": "statuses",
            "state": "states",
            "country": "countries",
        }[ex.kind]
        if getattr(explicit, target):
            continue
        current = getattr(merged, target)
        setattr(merged, target, sorted(set(current) | set(ex.values)))
        applied.append(InterpretedConstraint(kind=ex.kind, text=ex.text, values=ex.values))
    return merged, applied


def facets_for(session: Session, ids: list[str]) -> Facets:
    if not ids:
        return Facets(pool_size=0, phase={}, status={}, study_type={}, country={})

    def agg(expr_sql: str) -> dict[str, int]:
        rows = session.execute(
            text(
                f"SELECT v, count(*) FROM (SELECT {expr_sql} AS v FROM trials "  # noqa: S608
                "WHERE nct_id = ANY(:ids)) x WHERE v IS NOT NULL "
                "GROUP BY v ORDER BY 2 DESC LIMIT 30"
            ),
            {"ids": ids},
        ).all()
        return {str(k): int(c) for k, c in rows}

    return Facets(
        pool_size=len(ids),
        phase=agg(
            "unnest(CASE WHEN cardinality(phases)=0 THEN ARRAY['NONE']::varchar[] ELSE phases END)"
        ),
        status=agg("overall_status"),
        study_type=agg("study_type"),
        country=agg("unnest(countries)"),
    )


def run_lexical(
    session: Session, q: str, filters: SearchFilters, depth: int
) -> tuple[list[RankedItem], int, list[lexical.Term]]:
    res = lexical.lexical_search(session, q, filters, limit=depth)
    items = []
    for i, h in enumerate(res.hits, start=1):
        exp = Explanation(
            lexical_rank=i, lexical_score=round(h.score, 4) if h.score < 1e6 else None
        )
        if h.score >= 1e6:
            exp.signals.append("exact NCT identifier match")
        items.append(RankedItem(h.nct_id, h.score, exp))
    return items, res.total, res.terms


def fuse_entities(
    session: Session,
    ranked: list[RankedItem],
    recognized: "list[QueryEntity]",
    filters: SearchFilters,
    depth: int,
    weight: float,
    graph: bool = True,
) -> list[RankedItem]:
    """Rank-fuse the mode's ranking with the entity list: 1/(k+r) + w*c/(k+r_entity).

    ``c`` is the share of the query that the recognized entities account for (see
    ``entities.coverage``), so an entity that explains only part of a specific query
    ("EGFR" in "EGFR exon 20 insertion") cannot outvote the rest of it.
    """
    from app.search.entities import entity_ranking

    base_rank = {r.nct_id: i for i, r in enumerate(ranked, start=1)}
    hits = entity_ranking(session, recognized, filters, depth, base_rank=base_rank, graph=graph)
    if not hits:
        return ranked
    by_id = {r.nct_id: r for r in ranked}
    scores = {r.nct_id: 1.0 / (RRF_K + i) for i, r in enumerate(ranked, start=1)}
    best = {r.nct_id: i for i, r in enumerate(ranked, start=1)}
    for i, h in enumerate(hits, start=1):
        scores[h.nct_id] = scores.get(h.nct_id, 0.0) + weight / (RRF_K + i)
        best[h.nct_id] = min(best.get(h.nct_id, i), i)
        item = by_id.get(h.nct_id)
        if item is None:
            item = by_id[h.nct_id] = RankedItem(h.nct_id, 0.0)
        item.explanation.entity_rank = i
        item.explanation.entity_matches = h.reasons
        item.explanation.signals.append(
            f"linked to {len(h.covered)} recognized query "
            + ("entity" if len(h.covered) == 1 else "entities")
        )
    order = sorted(scores, key=lambda n: (-scores[n], best[n], n))[:depth]
    out = []
    for n in order:
        by_id[n].score = scores[n]
        out.append(by_id[n])
    return out


def search(
    session: Session,
    q: str,
    filters: SearchFilters,
    *,
    mode: SearchMode = "lexical",
    page: int = 1,
    page_size: int = 20,
    parse: bool = True,
    with_facets: bool = True,
    model: str | None = None,
    entities: bool = False,
    entity_weight: float = ENTITY_WEIGHT,
    entity_graph: bool = True,
) -> SearchResponse:
    timings: dict[str, float] = {}
    t0 = time.perf_counter()
    parsed = parse_query(q, known_countries(session)) if parse else None
    text_q = parsed.text if parsed else q
    merged, applied = merge_filters(filters, parsed) if parsed else (filters, [])
    timings["parse"] = (time.perf_counter() - t0) * 1000

    depth = max(POOL_SIZE, page * page_size)
    t1 = time.perf_counter()
    terms: list[lexical.Term] = []
    if mode == "lexical":
        ranked, total, terms = run_lexical(session, text_q, merged, depth)
        estimate = False
    else:
        from app.search.hybrid import run_mode  # imported lazily: needs embeddings

        ranked, total, terms = run_mode(session, mode, text_q, merged, depth, model=model)
        estimate = True
    timings["retrieve"] = (time.perf_counter() - t1) * 1000

    from app.search.entities import coverage, recognize

    t_e = time.perf_counter()
    recognized = recognize(session, text_q) if parse and text_q.strip() else []
    exact_id = bool(ranked) and "exact NCT identifier match" in ranked[0].explanation.signals
    cov = coverage(text_q, recognized) if recognized else None
    if entities and recognized and cov and not exact_id:
        ranked = fuse_entities(
            session, ranked, recognized, merged, depth, entity_weight * cov, entity_graph
        )
        total = max(total, len(ranked))
    timings["entities"] = (time.perf_counter() - t_e) * 1000

    start = (page - 1) * page_size
    page_items = ranked[start : start + page_size]
    ids = [r.nct_id for r in page_items]

    t2 = time.perf_counter()
    from app.services.trials import get_summaries

    summaries = get_summaries(session, ids)
    matched = lexical.matched_fields(session, ids, terms)
    results = []
    for offset, item in enumerate(page_items):
        if item.nct_id not in summaries:
            continue
        item.explanation.matched_terms = [
            MatchedTerm(term=lex, fields=fields)
            for lex, fields in sorted(matched.get(item.nct_id, {}).items())
        ]
        results.append(
            SearchResult(
                rank=start + offset + 1,
                score=round(item.score, 6),
                trial=summaries[item.nct_id],
                explanation=item.explanation,
            )
        )
    timings["hydrate"] = (time.perf_counter() - t2) * 1000

    facets = None
    if with_facets:
        t3 = time.perf_counter()
        facets = facets_for(session, [r.nct_id for r in ranked])
        timings["facets"] = (time.perf_counter() - t3) * 1000
    timings["total"] = (time.perf_counter() - t0) * 1000

    return SearchResponse(
        mode=mode,
        query=QueryInterpretation(
            raw=q,
            text=text_q,
            extracted=applied,
            applied_filters={
                k: v for k, v in merged.model_dump(mode="json").items() if v not in (None, [])
            },
            entities=[
                RecognizedEntity(
                    key=e.key,
                    type=e.entity_type,
                    name=e.name,
                    matched=e.matched,
                    alias_kind=e.alias_kind,
                )
                for e in recognized
            ],
            entity_coverage=None if cov is None else round(cov, 3),
        ),
        total=total,
        total_is_estimate=estimate,
        page=page,
        page_size=page_size,
        results=results,
        facets=facets,
        timing_ms={k: round(v, 2) for k, v in timings.items()},
    )


def corpus_size(session: Session) -> int:
    return session.execute(select(func.count()).select_from(Trial)).scalar_one()
