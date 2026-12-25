"""Lexical retrieval on PostgreSQL full-text search with IDF-weighted, field-weighted ranking.

Why not plain ``ts_rank(search_vector, websearch_to_tsquery(q))``?
- AND semantics: every word must match, so "Emerging GLP-1 treatments for liver disease"
  misses relevant trials that never say "emerging".
- No IDF: ``ts_rank`` weighs "cancer" (in half the corpus) like "KRAS" (in 2%).

Scoring used here (a BM25-like approximation that stays inside PostgreSQL):

    score(d) = sum_t idf(t) * ts_rank(W, vec_d, t)
             + 0.5 * sum_t idf(t) * ts_rank_cd(W, vec_d, all_terms)

- ``ts_rank`` per term already saturates term frequency and applies field weights
  W = {D: 0.1, C: 0.3, B: 0.6, A: 1.0} (description, summary, conditions/interventions, title).
- ``idf(t) = ln(1 + (N - df + 0.5) / (df + 0.5))`` from ``lexeme_stats`` (refreshed after
  ingestion from ``ts_stat``).
- The second term rewards documents containing *all* terms close together (cover density).

Candidate generation uses the GIN index with an OR of *selective* terms (df/N <= 20%); if a
query has no selective term ("breast cancer"), candidates must match all terms instead. This
keeps candidate sets small without losing documents that match the informative words.
"""

import math
import re
from dataclasses import dataclass, field

from sqlalchemy import ColumnElement, Float, bindparam, cast, func, literal, select, text, true
from sqlalchemy.dialects.postgresql import ARRAY, REAL, TSQUERY
from sqlalchemy.orm import Session

from app.models import CorpusStat, LexemeStat, Trial
from app.search.filters import SearchFilters, filter_clauses

FIELD_WEIGHTS = "{0.1,0.3,0.6,1.0}"  # D, C, B, A
SELECTIVE_DF_RATIO = 0.2
# Pruning to selective terms is a performance optimization; below this size it is not needed
# and df ratios are too noisy to be meaningful.
SELECTIVE_MIN_CORPUS = 1000
COVER_BONUS = 0.5
NCT_RE = re.compile(r"\bNCT\d{8}\b", re.IGNORECASE)
WEIGHT_FIELDS = {
    "A": "title",
    "B": "conditions/interventions/MeSH",
    "C": "summary",
    "D": "description",
}


@dataclass
class Term:
    lexeme: str
    df: int
    idf: float


@dataclass
class LexicalHit:
    nct_id: str
    score: float


@dataclass
class LexicalResult:
    hits: list[LexicalHit]
    total: int
    terms: list[Term]
    nct_ids_in_query: list[str] = field(default_factory=list)


def _quote_lexeme(lexeme: str) -> str:
    """tsquery literal for one already-normalized lexeme (no re-stemming)."""
    return "'" + lexeme.replace("'", "''") + "'"


def analyze(session: Session, query_text: str) -> list[Term]:
    if not query_text.strip():
        return []
    n = session.execute(select(CorpusStat.value).where(CorpusStat.key == "trials")).scalar() or 0
    rows = session.execute(
        text(
            "SELECT l.word, coalesce(s.ndoc, 0) FROM "
            "unnest(tsvector_to_array(to_tsvector('english', :q))) AS l(word) "
            "LEFT JOIN lexeme_stats s ON s.word = l.word"
        ),
        {"q": query_text},
    ).all()
    terms = []
    for word, df in rows:
        idf = math.log(1 + (n - df + 0.5) / (df + 0.5)) if n else 1.0
        terms.append(Term(word, df, max(idf, 0.01)))
    return terms


def _ranking_expr(terms: list[Term]) -> ColumnElement[float]:
    weights = cast(literal(FIELD_WEIGHTS), ARRAY(REAL))
    parts: list[ColumnElement[float]] = []
    for i, t in enumerate(terms):
        q = cast(bindparam(f"lex_{i}", _quote_lexeme(t.lexeme)), TSQUERY)
        parts.append(func.ts_rank(weights, Trial.search_vector, q) * literal(t.idf, Float))
    all_terms = cast(
        bindparam("lex_all", " & ".join(_quote_lexeme(t.lexeme) for t in terms)), TSQUERY
    )
    idf_sum = sum(t.idf for t in terms)
    parts.append(
        func.ts_rank_cd(weights, Trial.search_vector, all_terms, 1)
        * literal(COVER_BONUS * idf_sum, Float)
    )
    expr = parts[0]
    for p in parts[1:]:
        expr = expr + p
    return expr


def candidate_condition(terms: list[Term], n_docs: int) -> ColumnElement[bool]:
    if n_docs < SELECTIVE_MIN_CORPUS:
        q = " | ".join(_quote_lexeme(t.lexeme) for t in terms)
        return Trial.search_vector.op("@@")(cast(bindparam("cand_q", q), TSQUERY))
    selective = [t for t in terms if t.df / n_docs <= SELECTIVE_DF_RATIO]
    if selective:
        q = " | ".join(_quote_lexeme(t.lexeme) for t in selective)
    else:
        q = " & ".join(_quote_lexeme(t.lexeme) for t in terms)
    return Trial.search_vector.op("@@")(cast(bindparam("cand_q", q), TSQUERY))


def lexical_search(
    session: Session,
    query_text: str,
    filters: SearchFilters,
    limit: int = 200,
    *,
    count_total: bool = True,
) -> LexicalResult:
    nct_ids = sorted({m.upper() for m in NCT_RE.findall(query_text)})
    remaining = NCT_RE.sub(" ", query_text)
    terms = analyze(session, remaining)
    clauses = filter_clauses(filters)
    hits: list[LexicalHit] = []

    if nct_ids:  # exact identifier lookup always ranks first
        found = (
            session.execute(select(Trial.nct_id).where(Trial.nct_id.in_(nct_ids), *clauses))
            .scalars()
            .all()
        )
        hits = [LexicalHit(n, 1e6) for n in found]
    if not terms:
        if not nct_ids and not filters.is_empty():
            # filter-only browse: most recently updated first
            browse_ids = (
                session.execute(
                    select(Trial.nct_id)
                    .where(*clauses)
                    .order_by(Trial.last_update_posted_date.desc().nulls_last(), Trial.nct_id)
                    .limit(limit)
                )
                .scalars()
                .all()
            )
            total = session.execute(
                select(func.count()).select_from(Trial).where(true(), *clauses)
            ).scalar_one()
            return LexicalResult([LexicalHit(n, 0.0) for n in browse_ids], total, terms)
        return LexicalResult(hits, len(hits), terms, nct_ids)

    n_docs = (
        session.execute(select(CorpusStat.value).where(CorpusStat.key == "trials")).scalar() or 0
    )
    cond = candidate_condition(terms, n_docs)
    score = _ranking_expr(terms).label("score")
    rows = session.execute(
        select(Trial.nct_id, score)
        .where(cond, *clauses)
        .order_by(score.desc(), Trial.nct_id)
        .limit(limit)
    ).all()
    seen = {h.nct_id for h in hits}
    hits += [LexicalHit(nid, float(s)) for nid, s in rows if nid not in seen]
    total = len(hits)
    if count_total:
        total = session.execute(
            select(func.count()).select_from(Trial).where(cond, *clauses)
        ).scalar_one()
        total += sum(1 for h in hits if h.score >= 1e6)
    return LexicalResult(hits, total, terms, nct_ids)


def matched_fields(
    session: Session, nct_ids: list[str], terms: list[Term]
) -> dict[str, dict[str, list[str]]]:
    """For explanation: {nct_id: {lexeme: [fields it matched in]}}."""
    if not nct_ids or not terms:
        return {}
    rows = session.execute(
        text(
            "SELECT t.nct_id, u.lexeme, u.weights FROM trials t, unnest(t.search_vector) u "
            "WHERE t.nct_id = ANY(:ids) AND u.lexeme = ANY(:lex)"
        ),
        {"ids": nct_ids, "lex": [t.lexeme for t in terms]},
    ).all()
    out: dict[str, dict[str, list[str]]] = {}
    for nid, lexeme, weights in rows:
        fields = sorted(
            {WEIGHT_FIELDS[w] for w in (weights or [])}, key=list(WEIGHT_FIELDS.values()).index
        )
        out.setdefault(nid, {})[lexeme] = fields
    return out


def refresh_lexeme_stats(session: Session) -> int:
    """Recompute document frequencies for every lexeme (run after ingestion)."""
    session.execute(text("TRUNCATE lexeme_stats"))
    session.execute(
        text(
            "INSERT INTO lexeme_stats (word, ndoc) "
            "SELECT word, ndoc FROM ts_stat('SELECT search_vector FROM trials')"
        )
    )
    n = session.execute(select(func.count()).select_from(Trial)).scalar_one()
    session.execute(
        text(
            "INSERT INTO corpus_stats (key, value, refreshed_at) VALUES ('trials', :n, now()) "
            "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, refreshed_at = now()"
        ),
        {"n": n},
    )
    return int(session.execute(select(func.count()).select_from(LexemeStat)).scalar_one())
