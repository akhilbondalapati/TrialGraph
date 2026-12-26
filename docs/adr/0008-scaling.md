# ADR 0008: Scaling to the full corpus

- Status: accepted
- Date: 2026-12-25
- Milestone: M9

## Context

M9 grew the corpus 40× (4,653 → 188,028 trials) and re-ran every pipeline and benchmark.
Several things built for the dev corpus became slow or misleading at that size. This ADR
records what changed and what was measured and left alone. The numbers are in
docs/BENCHMARKS.md (sections 1c, 2, 2b, 4 and 5).

## Decisions

1. **Plan for SSD storage: `random_page_cost = 1.1`** (migration 0008, set per database).
   With the default of 4, broad lexical queries switched to sequential scans that read
   every row's tsvector from TOAST. For example, "cancer" ranked in 223 ms instead of
   91 ms, and its count took 347 ms instead of 26 ms. Selective queries keep the same
   plan. A database-level setting applies to the API, scripts and psql alike. The cost is
   one more value to set when the database is hosted elsewhere. A deployment on spinning
   disks should reset it.

2. **Cache `/statistics` until the data changes.** At full scale it takes about 5 s, and
   the analytics page calls it on every visit. The cache key is the total of PostgreSQL's
   per-table insert, update and delete counters (`pg_stat_user_tables`), so any write
   invalidates it. There is no TTL to tune and no stale window. The response carries
   `generated_at`, which the page shows. Trade-off: the first request after any write
   pays the full 5 s, and the counters reset if statistics are reset. Both are
   acceptable for an analytics page.

3. **Load the default embedding model at API startup.** Before, the first semantic request
   after start waited for the model load (6.1 s). Startup now loads the model and encodes
   one query, so the first hybrid request after start took 0.53 s at full scale. A failed
   load is logged, not fatal, because lexical search does not need the model. The cost is
   a few seconds of startup time and the model's memory, even if nobody uses semantic
   search.

4. **Opt-in HNSW drop-and-rebuild for bulk loads** (`embed --rebuild-index`). Inserting
   into the live index cost 1.14 ms per chunk; inserting without it cost 0.19 ms, plus
   105 s to build the index once over 385k vectors. Rebuilding wins for bulk loads, the
   live index wins for small updates, so the default is unchanged. Semantic search falls
   back to an exact scan while the index is missing, so a rebuild should not overlap
   heavy query traffic.

5. **Regenerate `ENGLISH_COLLISIONS` from the entity set** with
   `scripts/english_collisions.py` after each `enrich entities` (97 → 271 words; 240 after
   enrichment run 14).

6. **Not built in M9: two-stage lexical ranking.** The remaining lexical cost is
   `ts_rank` on every candidate (about 90 ms for 40k candidates). The latency target is
   met (warm p95 233 ms at concurrency 1, 326 ms at 4). Changing how results are ranked
   would also need a fresh held-out query set to evaluate, because both test splits are
   used. Deferred.

7. **Full-corpus evaluation labels are not committed.** `qrels-full.json` (several MB per
   set) is git-ignored and rebuilt from the committed criteria and overrides. The reviewed
   overrides and the scored results (`benchmarks/results/eval-full-*.json`) are committed.

## Consequences

- At 188k trials, every search mode and graph endpoint has p95 < 500 ms at concurrency
  1 and 4 on the development machine (M3 Pro, one API worker). The margin at
  concurrency 4 is small.
- New measured weaknesses, recorded rather than tuned on used test queries:
  - the "AD" product-code collision (section 1c);
  - gene-synonym links that look like codes, with `symbol_synonym` at 21/25
    (docs/ENTITY_LINK_AUDIT.md, audit 3). This was addressed after M9 by mechanism
    validation (ADR 0005, audit 4: 47/50, with a recall cost);
  - graph path search, whose p95 is ≈ 300 ms because of hub expansion.
