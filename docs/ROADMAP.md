# TrialGraph roadmap

Each milestone has explicit acceptance criteria. A milestone is marked complete in
`DEVELOPMENT.md` only after every criterion has been verified by running it, and the
verification (command + observed result) is recorded there.

## M1 — Foundation
- Monorepo layout (`backend/`, `frontend/`, `benchmarks/`, `docs/`, `scripts/`).
- FastAPI app with `/health` (liveness) and `/ready` (DB + pgvector check), typed settings from env.
- PostgreSQL 16+ with `vector` and `pg_trgm` extensions, Alembic baseline migration.
- React + TypeScript + Vite + Tailwind + TanStack Query shell that calls the API.
- Docker Compose (db, api, web) with health checks and a persistent volume.
- GitHub Actions: ruff, pytest (with a Postgres+pgvector service container), ESLint, `tsc`, Vite build.

**Done when:** `make test` passes locally against a real Postgres; `docker compose up` serves
`/ready` = ok and the web shell renders; CI workflow is syntactically valid and mirrors local commands.

## M2 — Clinical trial ingestion (ClinicalTrials.gov API v2)
- HTTP client with exponential backoff + jitter, `Retry-After` handling, client-side rate limiting.
- Pydantic validation of the raw study payload; normalization into relational tables.
- Idempotent upserts keyed on NCT id; content hash to skip unchanged records.
- Ingestion runs table: checkpoint (page token), resumable runs, incremental watermark
  (`LastUpdatePostDate`), stats, errors.
- Raw payload retained for re-normalization without re-fetching.
- Data-quality report (missing fields, duplicates, date anomalies).
- CLI: `ingest dev`, `ingest full`, `ingest incremental`, `ingest resume`, `quality-report`.

**Done when:** fixture-based tests cover parsing, malformed payloads, duplicate records,
idempotent re-ingest and resume; a real dev ingestion (≥2,000 trials) completes and a second
run reports ~0 changed rows.

## M3 — Lexical search
- Weighted `tsvector` (title A, conditions/interventions/keywords B, summary C, description D) + GIN.
- Query parsing: phase / status / location constraints extracted from natural language.
- Shared filter layer (phase, status, condition, intervention, country, state, sponsor, study type, dates).
- `GET /api/v1/search?mode=lexical`, `GET /api/v1/trials`, `GET /api/v1/trials/{nct_id}`.
- Baseline latency benchmark with `EXPLAIN ANALYZE` notes.

**Done when:** API tests for search, filters, pagination, validation errors pass; benchmark
script emits machine-readable latency results.

## M4 — Semantic search
- Embedding registry (model name, revision, dimension); chunking for long descriptions.
- Batch, incremental (hash-based) embedding generation; pgvector storage; HNSW partial index per model.
- Model comparison: lightweight general model vs. biomedical model (quality, latency, memory, license).
- `mode=semantic`, with the same filters (iterative HNSW scans so filters don't destroy recall).

**Done when:** embeddings generated for the dev corpus for ≥2 models; ADR records the measured comparison.

## M5 — Hybrid search
- Reciprocal Rank Fusion of lexical + semantic, entity-aware boosts (exact drug/gene/condition matches).
- Per-result relevance explanations.
- Evaluation framework: query set (dev/held-out split), relevance judgments, P@5, P@10, R@10, MRR, nDCG@10, latency percentiles.

**Done when:** `benchmarks/run_eval.py` produces a JSON + markdown comparison of all modes.

## M6 — Biomedical enrichment
- PubMed (NCBI E-utilities): trial-referenced publications, abstracts, MeSH, DOI.
- Open Targets Platform: diseases, targets, drugs, mechanisms of action, target–disease associations.
- Entity resolution: identifier-first (MeSH, EFO, ChEMBL, Ensembl), alias normalization, guarded fuzzy matching.

## M7 — Knowledge graph
- Derived edge table with evidence + provenance, direct vs. inferred flag.
- Neighborhood, multi-hop traversal with cycle prevention and size limits, shortest path, type filters.
- Graph-enhanced retrieval experiment.

## M8 — Frontend
- Search workspace, trial detail, graph explorer (Cytoscape.js), analytics dashboard (Recharts).

## M9 — Scaling and optimization
- ≥50k trials; profile with `EXPLAIN ANALYZE`; index tuning; cache evaluation; cold vs. warm benchmarks.

## M10 — Production readiness
- Playwright E2E, accessibility pass, security review, deployment docs, architecture diagrams, final analysis.
