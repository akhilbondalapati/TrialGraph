# ADR 0002 — IDF-weighted lexical ranking inside PostgreSQL

**Status:** accepted · 2026-12-25

## Context
PostgreSQL full-text search gives us stemming, field weights (A–D labels) and GIN indexes, but
`ts_rank` has no inverse document frequency and `websearch_to_tsquery` is conjunctive. On the
dev corpus "cancer" occurs in 2,318 of 4,653 trials and "kras" in 98, yet `ts_rank` weighs them
equally; conjunctive matching drops relevant trials when a query contains words such as
"emerging" that the registry text never uses.

## Decision
- Score = Σ_t idf(t)·ts_rank(W, vec, t) + 0.5·Σidf·ts_rank_cd(W, vec, all terms), with
  BM25 idf from a `lexeme_stats` table refreshed from `ts_stat` after each ingestion, and field
  weights D 0.1, C 0.3, B 0.6, A 1.0.
- Candidates via GIN: OR of selective terms (df/N ≤ 20%); conjunction if no term is selective;
  OR of all terms below 1,000 documents (pruning is only a performance measure).
- Exact NCT identifiers short-circuit to the top.
- Alternatives considered: `pg_search`/ParadeDB BM25 (extra extension, not in the stock pgvector
  image), Elasticsearch/OpenSearch (second datastore to keep consistent, unjustified at this scale).

## Consequences
- Rare, informative terms dominate ranking; tf saturates per term via `ts_rank`.
- Cost grows with candidates × query terms. `EXPLAIN ANALYZE` on the dev corpus (4,653 trials):
  "Emerging GLP-1 treatments for metabolic liver disease" → seq scan, 1,326 candidates,
  24 ms, 46k shared buffer hits (tsvector detoasting). Projected to be the main lexical
  bottleneck at 50k+ trials; planned mitigation in M9: two-stage ranking (cheap single
  `ts_rank` to top-k, IDF rerank of top-k) and measuring GIN vs. seq plans at scale.
