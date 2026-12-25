"""Semantic and hybrid modes.

Hybrid = Reciprocal Rank Fusion (Cormack et al., 2009):

    rrf(d) = sum over retrievers r of 1 / (k + rank_r(d)),   k = 60

RRF uses ranks only, so it needs no calibration between BM25-like lexical scores and cosine
similarities, and a document ranked highly by either retriever surfaces. Entity-aware boosts
are added in a later milestone and reported in the explanation.
"""

from sqlalchemy.orm import Session

from app.schemas.search import Explanation
from app.search import lexical
from app.search.engine import RankedItem, run_lexical
from app.search.filters import SearchFilters
from app.search.semantic import semantic_search

RRF_K = 60


def rrf_fuse(
    rankings: dict[str, list[str]], k: int = RRF_K, weights: dict[str, float] | None = None
) -> list[tuple[str, float]]:
    """Fuse ranked id lists. Ties broken by best individual rank, then id (deterministic)."""
    scores: dict[str, float] = {}
    best_rank: dict[str, int] = {}
    for name, ids in rankings.items():
        w = (weights or {}).get(name, 1.0)
        for rank, doc in enumerate(ids, start=1):
            scores[doc] = scores.get(doc, 0.0) + w / (k + rank)
            best_rank[doc] = min(best_rank.get(doc, rank), rank)
    return sorted(scores.items(), key=lambda kv: (-kv[1], best_rank[kv[0]], kv[0]))


def run_mode(
    session: Session,
    mode: str,
    q: str,
    filters: SearchFilters,
    depth: int,
    *,
    model: str | None = None,
) -> tuple[list[RankedItem], int, list[lexical.Term]]:
    if not q.strip():  # filter-only browsing has no semantic signal
        return run_lexical(session, q, filters, depth)

    sem = semantic_search(session, q, filters, limit=depth, model=model)
    if mode == "semantic":
        items = [
            RankedItem(
                h.nct_id,
                h.similarity,
                Explanation(
                    semantic_rank=i,
                    semantic_similarity=round(h.similarity, 4),
                    signals=[f"semantic match on {h.chunk_kind}"],
                ),
            )
            for i, h in enumerate(sem, start=1)
        ]
        terms = lexical.analyze(session, q)
        return items, len(items), terms

    lex_items, lex_total, terms = run_lexical(session, q, filters, depth)
    fused = rrf_fuse(
        {"lexical": [i.nct_id for i in lex_items], "semantic": [h.nct_id for h in sem]}
    )
    lex_by_id = {i.nct_id: (rank, i) for rank, i in enumerate(lex_items, start=1)}
    sem_by_id = {h.nct_id: (rank, h) for rank, h in enumerate(sem, start=1)}
    items = []
    for doc, score in fused[:depth]:
        exp = Explanation()
        if doc in lex_by_id:
            rank, li = lex_by_id[doc]
            exp.lexical_rank, exp.lexical_score = rank, li.explanation.lexical_score
            exp.signals += li.explanation.signals
        if doc in sem_by_id:
            rank, sh = sem_by_id[doc]
            exp.semantic_rank, exp.semantic_similarity = rank, round(sh.similarity, 4)
            exp.signals.append(f"semantic match on {sh.chunk_kind}")
        if doc in lex_by_id and doc in sem_by_id:
            exp.signals.append("found by both lexical and semantic retrieval")
        items.append(RankedItem(doc, score, exp))
    return items, max(lex_total, len(items)), terms
