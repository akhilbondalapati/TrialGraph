# Development log

Living status document. Every "done" item lists how it was verified. AI assistance: this
codebase is being built with Claude Code (Claude Opus 5.5), and commits carry a
`Co-Authored-By` trailer.

## Environment used so far
- macOS (Apple M3 Pro, 11 cores, 18 GB RAM), Python 3.12.4 (uv 0.14), Node 25 / npm 11.
- Local PostgreSQL 18.7 + pgvector 1.0.0 (Homebrew) on port 5433 for development/tests.
  Start it with `LC_ALL=en_US.UTF-8` (otherwise: "postmaster became multithreaded").
- Docker 29.5 via Colima for the Compose stack (`pgvector/pgvector:pg18`).
- Embedding models cached under `.local/hf` (`HF_HOME`), git-ignored.

## Milestones
| # | Milestone | Status |
|---|---|---|
| 1 | Foundation | ✅ done |
| 2 | ClinicalTrials.gov ingestion | ✅ done (dev profile; full profile implemented, not yet run) |
| 3 | Lexical search + API | ✅ done |
| 4 | Embeddings + semantic search | ✅ done |
| 5 | Hybrid search + evaluation | ✅ done, except entity-aware boosts (moved to M6, which needs entity resolution) |
| 6 | PubMed / Open Targets enrichment, entity resolution | ⏳ next |
| 7–10 | see docs/ROADMAP.md | not started |

### M1 — Foundation (verified 2026-12-25)
- `uv run pytest` → 4 passed (includes `/ready` against a migrated Postgres).
- `ruff check`, `ruff format --check`, `mypy app` → clean.
- Frontend: `npm run lint`, `npm test` (2 passed), `npm run build` → clean.
- `docker compose up -d --build` → db healthy, migration `0001` applied by the `migrate`
  service, api healthy, `GET :8080/ready` (through nginx) → `{"status":"ok",...}`, SPA deep
  link `/graph` → 200.

### M2 — ClinicalTrials.gov ingestion (verified 2026-12-25)
- Real `trialgraph ingest dev` against API v2: run 1 failed on a ZIP code longer than
  `varchar(20)`. Migration 0003 widened free-text columns, then `ingest resume` completed
  the run from its checkpoint: 5,100 records → 4,653 trials, 447 cross-query duplicates,
  0 rejected, 139.4 s.
- Idempotency: re-running gave 0 inserted, 0 updated, 5,100 unchanged.
- Data-quality report: `docs/data-quality-dev.md` (0 hash mismatches; 28 trials without a
  start date, 370 without locations, 431 without condition MeSH).
- Tests (no network): pagination, resume, rejected page token → restart, concurrent-run
  advisory lock, incremental window, PII stripping, child-row replacement.

### M3 — Lexical search (verified 2026-12-25)
- Weighted tsvector + IDF-weighted ranking (ADR 0002); deterministic query parser for
  phase / status / country / US state; shared filters; `/api/v1/search`, `/trials`,
  `/trials/{nct_id}`, `/statistics`.
- Latency: HTTP warm p95 37.6 ms at concurrency 1 (see docs/BENCHMARKS.md).

### M4–M5 — Semantic and hybrid search, evaluation (verified 2026-12-25)
- Three embedding models embedded over 9,869 chunks. Throughput, index size and memory
  are in ADR 0003.
- Hybrid RRF (ADR 0004); `model=` request parameter; explanations per result.
- Evaluation: 42 queries, dev/test split, graded labels over the whole corpus plus a blind
  AI review of pooled results. Held-out test scored once, after its review.
  Results and significance tests: docs/BENCHMARKS.md. Summary: tuned lexical beats
  stock FTS (p < 0.05 on both splits); hybrid vs lexical is a statistical tie.
- `uv run pytest` → 97 passed; ruff (backend + benchmarks), ruff format, mypy → clean.

## Measured results (dev corpus, 4,653 trials)
| metric | value | source |
|---|---|---|
| hybrid_minilm P@10 / nDCG@10, test split | 0.924 / 0.897 | benchmarks/results/eval-test.json |
| lexical P@10 / nDCG@10, test split | 0.914 / 0.925 | same |
| HTTP warm p95, hybrid, concurrency 1 / 4 | 43.1 ms / 103.3 ms | benchmarks/results/latency-all-c*.json |
| first semantic request after process start | 6.1 s (model load) | manual, 2026-12-25 |

The roadmap targets (50k+ trials, 100k+ entities, 250k+ relationships, P@10 ≥ 0.80 and
P95 < 500 ms at that scale) are **not yet met or measured**.

## Technical decisions
- ADR 0001: sync SQLAlchemy + psycopg 3.
- ADR 0002: weighted tsvector + IDF-weighted `ts_rank` instead of an external engine.
- ADR 0003: default embedding model all-MiniLM-L6-v2 (chosen on dev; bge-small was slightly
  better on test, but the difference is not significant, so the default was not changed).
- ADR 0004: RRF k=60, equal weights; hybrid stays the default mode.
- TypeScript pinned to 6.0.x: TS 7 is not yet supported by typescript-eslint.
- Postgres 18 images mount the volume at `/var/lib/postgresql`.
- MedCPT excluded from the model comparison (licence "other", not reviewed).

## Known issues / blockers
- **No GitHub remote:** all commits are local. Creating a repository and pushing needs the
  owner's decision (visibility, account), and commits carry the author's email.
- CI workflow has not run on GitHub yet.
- Relevance labels are rule-based plus AI review, not expert-reviewed. The test split has
  been used once; later retrieval changes need a new held-out set.
- Hybrid loses to lexical on precise entity queries (HER2-low, BRCA1/2, KRAS G12D). The
  planned fix is entity-aware weighting after M6.
- The model loads on the first semantic request (6.1 s). Preloading at startup is planned
  for M9.
- ClinicalTrials.gov terms page is JS-rendered and was not machine-verified. Re-read it
  before any redistribution of data (docs/DATA_SOURCES.md).

## Next actions
- M6: PubMed linkage via trial references and NCT-id search (E-utilities, ≤3 req/s
  without key), Open Targets target–disease and drug data (CC0), identifier-first entity
  resolution (MeSH / ChEMBL / Ensembl ids), provenance on every entity and link.
