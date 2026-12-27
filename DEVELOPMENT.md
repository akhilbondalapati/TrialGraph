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
| 2 | ClinicalTrials.gov ingestion | ✅ done (dev profile; full profile run in M9) |
| 3 | Lexical search + API | ✅ done |
| 4 | Embeddings + semantic search | ✅ done |
| 5 | Hybrid search + evaluation | ✅ done, except entity-aware boosts (moved to M6, which needs entity resolution) |
| 6 | PubMed / Open Targets enrichment, entity resolution | ✅ done (entity-aware search boosts deferred to M7, see below) |
| 7 | Knowledge graph + API | ✅ done (graph-enhanced retrieval measured on a new held-out set) |
| 8 | Frontend | ✅ done |
| 9 | Scaling and optimization | ✅ done |
| 10 | Production readiness (docs/ROADMAP.md) | ✅ done (no public deployment; see docs/DEPLOYMENT.md) |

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

### M6 — PubMed and Open Targets enrichment (verified 2026-12-25)
- Live API behaviour checked before coding (docs/DATA_SOURCES.md): NCBI rate-limit header,
  EFetch over POST, Open Targets 26.09 schema and batch sizes.
- `trialgraph enrich publications` (run 3): 7,375 cited PMIDs → 7,371 stored, 4 not returned
  by NCBI, 69 s. A re-run fetched only the 4 missing PMIDs and inserted 0. No email is sent
  to NCBI unless one is configured.
- `trialgraph enrich entities`: five real runs. Each run's audit found problems that the
  next run fixed:
  - Run 5 → 6: `mapIds` turned out to be search-backed, not exact. Candidates are now
    verified against each entity's own names, salt forms collapse to the parent molecule,
    and associations backed only by text mining or clinical precedence are dropped.
  - Run 6 → 7: AACT-derived drug synonyms are ignored (NIVOLUMAB listed "pembrolizumab").
    Ambiguous intervention names went from 2,282 to 143.
  - Run 7 → 8: after manual audit 1, letters-only gene tokens need corroboration,
    measurement traits are excluded, and bispecifics are not split.
  - Run 8 → 9: after audit 2, gene-name parts of combinations are not resolved as drugs.
- Manual precision audits (docs/ENTITY_LINK_AUDIT.md):
  - Audit 1: 166/175 overall; gene mentions 18/25.
  - Audit 2, fresh seed: gene-mention methods 74/75; split combinations 22/25.
- `uv run pytest` → 123 passed; ruff (backend + benchmarks), ruff format, mypy → clean.
  The pipeline tests use a fake Open Targets client that behaves like the real one:
  noisy candidates, wrong AACT synonyms, a salt form, a measurement trait, a bispecific and
  a text-mining-only association.

### M7 — Knowledge graph, graph API, entity-aware ranking (verified 2026-12-25)
- **Migration 0007**: `graph_builds`, `graph_nodes` and `graph_edges`, plus a trigram index
  on entity aliases. `trialgraph graph build` gave build 1 in 1.3 s: 15,164 nodes and 75,806
  edges (68,582 direct, 7,224 inferred `investigated_for`). The build's integrity checks
  (predicate/type agreement, inferred flag, confidence range) reported 0 violations.
- **API**:
  - `/graph/neighbors`, `/graph/subgraph`, `/graph/path`, `/graph/stats`;
  - `/entities` (search by id, alias, prefix and fuzzy), `/entities/{type}/{id}` with its
    `/trials` and `/publications`;
  - `/publications/{pmid}`, `/trials/{nct_id}/entities`.
  Every edge returns its evidence (source ids and URLs), method and confidence. Inferred
  edges are excluded unless asked for, and labelled when returned. Truncation is always
  reported (`capped`, `truncated_*`, `exhaustive`).
- **Paths**: bidirectional BFS that finds and counts *all* shortest paths. The count is
  exact even through shared nodes, which a mutation test checks. Paths are ranked
  direct-first, then by strength.
- **Entity-aware search ranking** (ADR 0007), on by default:
  - Protocol: new 30-query set pre-registered (3f973d5), dev-only design, implementation
    frozen (8435c11), blind test-pool review committed (71e0eff), test scored once.
  - Result: nDCG@10 +0.13 in every mode (p ≤ 0.007); the API default, hybrid MiniLM, went
    from 0.668 to 0.803.
  - No significant change on the M5 queries.
- `uv run pytest` → 150 passed (27 new graph and entity-ranking tests). ruff, ruff format
  and mypy → clean. Frontend lint and tests → clean.
- **Latency on real data** (warm p95, HTTP, concurrency 1):
  - neighbours 4.1 ms, subgraph 34 ms, paths 11–28 ms, entity search 13 ms;
  - the search entity signal adds 1–2 ms.

### M8 — Frontend (verified 2026-12-25)
- **Search workspace** (`/`): the whole state lives in the URL (query, mode, filters, page,
  entity ranking, query parsing), so a result list can be shared and the back button works.
  - The query interpretation is shown: filters read from the query (shown checked and
    locked in the sidebar, with "search the words literally" to undo them), recognized
    entities linking to the graph, and an entity-ranking switch with its query coverage.
  - Each result has a "Why this result" panel: per-retriever ranks, matched terms by
    field, entity links and signals.
  - Facet counts are labelled with the number of ranked candidates they cover.
- **Trial detail** (`/trials/:nct`): registry facts, design, eligibility, outcomes, sites
  and publications. Linked entities show the registry text, resolution method and
  confidence of each link.
- **Graph explorer** (`/graph`), with Cytoscape.js:
  - neighbourhood and connection (shortest-path) modes, with filters for inferred edges,
    node types, relationships and minimum confidence;
  - truncation notices from the API's limits; double-click to expand a node;
  - node and edge panels with provenance and evidence links;
  - inferred edges dashed and labelled, with a note that they say nothing about efficacy;
  - a text alternative to the canvas: a node list, plus each selected node's connections
    as buttons.
  - Node identity uses colour and shape. The five colours were run through the dataviz
    palette validator: the earlier trial-blue/gene-violet pair was indistinguishable
    under deuteranopia (ΔE 0.4). The new set passes all-pairs (CVD ΔE 8.3, normal 17.2).
- **Analytics** (`/analytics`), with Recharts:
  - totals, enrichment coverage, graph edges (direct vs inferred), phase, status, start
    year, enrollment, top conditions, countries, sponsors, drugs and genes;
  - link methods and source freshness;
  - every chart has a table view and per-bar tooltips; drug and gene bars open the graph.
- **Backend changes made for the frontend**, each with tests:
  - typed `/statistics` (coverage, entity, link and graph aggregates; drops a count of a
    table that no longer existed);
  - `facets.pool_size`;
  - `trialgraph api-types`, which writes `frontend/src/api/schema.ts` from the OpenAPI
    schema; a test fails when it is stale (openapi-typescript needs TypeScript 5);
  - two bugs found while building the UI, both fixed with regression tests:
    - per-node fan-out let one relationship type crowd out the others (KRAS showed only
      diseases);
    - the phase facet counted no-phase trials as `NA` while the `NA` filter excluded
      them; there is now a separate `NONE` key.
- **Checks**: backend `uv run pytest` → 155 passed; ruff, ruff format and mypy → clean.
  Frontend `npm run lint`, `tsc -b` → clean; `npm test` → 19 passed (URL state, graph
  helpers, formatting, page tests with a mocked API). Two mutations (locked query filter,
  inferred-edge flag) were each caught by a test. `npm run build` → clean.
- **Manual check** of every page in a browser against the running API on the dev corpus:
  search ("Keytruda phase 3 lung cancer in Spain"), trial NCT06793215, the KRAS
  neighbourhood with provenance of "SOTORASIB targets KRAS", the SEMAGLUTIDE →
  Alzheimer disease connection, and analytics. Problems seen there were fixed:
  - interventions rendered as `[object Object]`;
  - the lead sponsor was listed again as a collaborator;
  - a duplicated "N/A" phase bar;
  - the fan-out and phase-facet bugs above.

### M9 — Scaling and optimization (verified 2026-12-25)
- **Full corpus:** `ingest full` loaded every interventional drug or biological study that
  started in 2008 or later: 185,786 records, 0 rejected, 583 s. The corpus is now 188,028
  trials (7 GB database).
  - PubMed: 218,513 publications stored. One run stopped on a transient NCBI HTTP 400 and
    the next resumed from the stored set; failed runs now keep the response body.
  - MiniLM embeddings: 385,638 chunks.
  - Open Targets enrichment (run 13, 1.6 h): 14,686 entities, 506,642 trial–entity links,
    188,258 relations.
  - Graph build 2: 421,227 nodes, 1,417,389 edges, 35 s.
  - BGE-small and PubMedBERT were not re-embedded; they still cover only the dev chunks.
- **Profiling and tuning** (docs/BENCHMARKS.md section 5, ADR 0008):
  - `EXPLAIN ANALYZE` showed broad lexical queries switching to sequential scans over
    TOAST. Migration 0008 sets `random_page_cost = 1.1`, which keeps them on the GIN
    index: "cancer" ranks in 91 ms instead of 223 ms, and counts in 26 ms instead of 347 ms.
  - `/statistics` (5.1 s at full scale) is cached until any table's write counters change.
  - The API loads the default model at startup: the first hybrid request takes 0.53 s,
    down from 6.1 s.
  - `embed --rebuild-index` drops and rebuilds HNSW for bulk loads; the alternative,
    inserting into the live index, costs 1.14 ms per chunk against 0.19 ms.
  - `ENGLISH_COLLISIONS` was regenerated from the full entity set by a new script
    (97 → 271 words).
- **Cold vs. warm latency**, HTTP, 35 queries, one API worker:
  - Warm p95 at concurrency 1: lexical 233 ms, semantic 28 ms, hybrid with entities
    292 ms. At concurrency 4: 326, 61 and 438 ms.
  - Process-cold passes (no cached query embedding) and a pass right after a PostgreSQL
    restart are in BENCHMARKS section 2; hybrid's first pass after the restart had
    p95 395 ms.
  - Graph endpoints: p95 ≤ 302 ms.
- **Retrieval at full scale** (BENCHMARKS section 1c):
  - Every system was run blind, then 325 newly pooled rule-0 results were reviewed
    (Claude, AI reviewer), then all systems were scored once.
  - API default P@10: 0.969 (v1), 0.967 (v2). P@10 is inflated at this scale because
    queries have thousands of relevant trials. Both test splits had been used before.
  - The entity signal still helps the v2 query types (+0.12 nDCG@10, p = 0.003).
  - New failure: the query "AD" scores 0 because of "AD-nnn" product codes.
- **Entity link audit 3** (fresh seed, all methods): 220/225 correct. `symbol_synonym`
  fell to 21/25: gene synonyms that look like codes collide with trial acronyms and
  product codes.
- **Frontend at scale:** search (395 ms in the browser), analytics and the pembrolizumab
  graph hub were checked in a browser against the full corpus. One bug found and fixed:
  the enrollment chart clipped its "100,000" tick. The spinner's model-load hint was
  removed.
- **Checks at the end of M9:** backend `uv run pytest` → 162 passed (new: index drop and
  rebuild, SSD planner setting, statistics cache and fingerprint, PubMed error body, model
  preload and preload failure); ruff, ruff format, mypy and `alembic check` → clean.
  Frontend lint and `tsc -b` → clean; `npm test` → 21 passed; `npm run build` → clean.

### M9 follow-up — Gene-synonym validation (verified 2026-12-26)
- **Why:** audit 3 found `symbol_synonym` at 21/25. Gene synonyms that look like codes were
  linked without corroboration: product codes (CT120), trial acronyms (CISS2), enzyme
  names (CPG2).
- **Rule** (`decide_symbol`, `_corroborate_symbol_mentions`, ADR 0005):
  - A hyphenated spelling of the approved symbol (IL-2, IGF-1) counts as the approved
    symbol.
  - Any other synonym with a digit is provisional. It is kept as `symbol_synonym` only when
    a linked drug's ChEMBL mechanism confirms the same synonym → target mapping in at least
    2 trials; in the trial itself, that evidence makes it `symbol_corroborated`.
  - The threshold was set before the audit and not tuned.
- **Enrichment run 14** (67 min, 7,704 requests):
  - Gene-mention links: 18,522 (was 19,926). `symbol_synonym` 3,266 (was 5,630),
    `symbol_exact` 4,895 (was 4,182), `symbol_corroborated` 10,361 (was 10,114).
  - 1,405 unconfirmed synonym mentions were dropped.
  - 269 fewer targets are linked, so their associations went too: entity relations fell to
    173,020.
  - Graph rebuilt: 420,958 nodes, 1,400,747 edges, 70 s. `ENGLISH_COLLISIONS` was
    regenerated: 271 → 240 words.
- **Audit 4** (blind, 150 links, AI reviewer; docs/ENTITY_LINK_AUDIT.md):
  - Kept `symbol_synonym`: 47/50 (0.94 [0.84, 0.98]). All three errors are the CYP3A
    subfamily.
  - `symbol_exact`: 47/50. Approved symbols collide with codes (PEX10, CR1, PI3); that
    error rate already existed before this change.
  - Dropped links: 37/50 were correct. The rule removes about 370 wrong links at the cost
    of about 1,050 correct ones: CD markers, PD-L2, NKG2D, C1-INH, and disease names that
    are also gene aliases.
- **Retrieval:** both full-corpus query sets were re-run with metrics hidden.
  - Every system returned identical top-10 rankings, with no new pairs to review.
  - All metrics are unchanged from M9.
  - The eval cannot see this change: no query names a dropped synonym, so it shows no
    regression but does not measure the recall loss.
- **Checks:** backend `uv run pytest` → 164 passed (new: hyphenated approved symbol,
  provisional digit synonyms; the pipeline fixture now covers validated, single-trial and
  never-confirmed synonyms); ruff, ruff format and mypy → clean.

### M10 — Production readiness, part 1 (verified 2026-12-26; branch `feat/production-readiness`)
- **End-to-end tests** (Playwright, `frontend/e2e/`, `npm run test:e2e`):
  - They run against the real stack: the production build via `vite preview`, then FastAPI,
    then the local full-corpus database.
  - `playwright.config.ts` starts the API and the preview server unless they are already
    running. `E2E_BASE_URL` points the tests at another deployment.
  - The Vite dev server is not used, because it reloads the page when it first optimizes a
    lazily loaded dependency, which made tests flaky.
  - The suite has 26 tests:
    - 12 functional tests: search, filters and URL state, trial detail, graph explorer,
      analytics, 404;
    - 8 axe-core scans;
    - 4 keyboard tests;
    - 2 CSP and header tests.
  - All 26 passed on four consecutive full runs (about 25 s each).
  - They need an ingested, enriched database, so CI does not run them. CI does lint and
    type-check them.
- **Accessibility:**
  - axe-core checks WCAG 2.1 A/AA on 8 pages and states. It found 2 problems, both fixed:
    - unselected segmented-control options had 4.48:1 contrast;
    - the trial's site list scrolled but could not be reached by keyboard.
  - Beyond what axe checks:
    - a skip link;
    - focus moves to the content on page change;
    - a title per page;
    - segmented controls follow the ARIA radio-group pattern (arrow keys, one tab stop).
  - The graph explorer is tested without a mouse: picker, node list, Expand.
  - This is automated checking plus keyboard tests. No screen-reader session or manual
    audit by a person was done.
- **Security review** (docs/SECURITY.md):
  - Probes with hostile input found 5 API issues, all fixed with tests (20 in
    `tests/test_security.py`):
    - a NUL byte gave a 500;
    - unhandled errors returned plain text;
    - `X-Request-ID` was reflected unvalidated;
    - no security headers were set;
    - free-text filters had no length cap.
  - nginx now serves a strict same-origin CSP (Cytoscape's one inline stylesheet is allowed
    by hash) and security headers, and rate-limits the API (10 r/s, burst 40, JSON 429).
    This was checked in Docker with the deployment's nginx image.
  - Links from data render only for http(s) URLs.
  - Queries no longer retry 4xx errors.
  - `pip-audit` (163 locked packages) and `npm audit` reported no known vulnerabilities.
    No secrets were found in the git history.
- **Checks:**
  - backend: `uv run pytest` → 184 passed; ruff, ruff format, mypy and `alembic check` →
    clean;
  - frontend: lint and typecheck → clean; vitest → 27 passed; build → ok; e2e → 26 passed.

### M10 — Production readiness, part 2 (verified 2026-12-26; branch `docs/deployment`)
- **Deployment guide** (docs/DEPLOYMENT.md): one host with Docker Compose and the production
  override. It covers topology, requirements, configuration, loading data, TLS and proxy
  guidance, updates, upgrades, backup and restore, logs, a configuration reference,
  troubleshooting, and what was not verified. Nothing was provisioned.
- **Verified by following it** in a separate Compose project (`-p tgdeploy`, port 8090) from
  empty volumes, on Colima (Linux arm64 VM, 4 CPUs, 6 GB):
  - `ingest dev` 4,653 trials in 23 s; `enrich publications` 7,371 records in 63 s;
    `embed --model minilm` 9,869 chunks in about 200 s on CPU; `enrich entities` in 654 s
    (1,200 diseases, 1,118 drugs, 801 targets); `graph build` 15,143 nodes and 75,061
    edges in 3 s. Database 291 MB.
  - Through nginx: `/ready` ok; hybrid search for "KRAS G12C lung cancer" returned 893
    trials in 29 ms (API time); trial, subgraph and path endpoints returned 200; the web
    app was checked in a browser. The API and database ports were closed from the host.
  - Backup with `pg_dump -Fc --create` (5 s, 80 MB), then `dropdb` and `pg_restore
    --create`: all rows back and `random_page_cost = 1.1` kept. A dump without `--create`
    loses that setting; the guide says so.
- **Deployment bugs found by that run, all fixed:**
  - The ML image installed CUDA torch and 15 NVIDIA packages: 7.24 GB, and the build ran
    the 40 GB Docker disk out of space. Linux now takes CPU-only torch from the PyTorch
    index (macOS unchanged). With the next fix, the image is 2.22 GB.
  - The models volume was root-owned, so the API (uid 10001) could not download the model.
    The image now creates `/models` owned by the API user. `chown -R /app` duplicated the
    1.55 GB virtualenv in another layer; the code now stays root-owned and read-only to
    the API.
  - `embed` failed building the HNSW index: Docker's 64 MB `/dev/shm` is too small for
    `maintenance_work_mem=512MB`. The database container now has `shm_size: 1gb`.
  - The API contacted Hugging Face on every start (metadata checks), not only the first.
    `HF_HUB_OFFLINE` can now be set in `.env`; with 1, a restart made no such request and
    loaded the model from the volume in 2.3 s.
- **Architecture diagrams** (docs/ARCHITECTURE.md): data pipeline (what each command
  writes), ingestion run lifecycle, entity resolution, API request path and graph
  traversal, plus the deployment topology in docs/DEPLOYMENT.md. Every Mermaid block in
  docs/ parses with mermaid 11, and each was checked rendered in a browser.
- **Checks:** backend `uv run pytest` → 184 passed; ruff, ruff format, mypy, `alembic check`
  and `uv lock --check` → clean.
- **CI on GitHub runs now.** Until 2026-12-26 GitHub had never started a workflow run, though
  the workflow was registered and repository settings allowed Actions. The owner pressed the
  enable button in the repository's Actions tab. The first run (PR #1) passed the backend,
  frontend and docker jobs.

### M10 — Production readiness, part 3: final analysis (2026-12-26)
- docs/FINAL_ANALYSIS.md: what was built, the targets scorecard, what the retrieval,
  latency, data-quality and engineering results show and how far to trust them, decisions in
  hindsight, and prioritized next steps. It introduces no new measurements beyond the
  checks below; every other number is cited from BENCHMARKS.md, ENTITY_LINK_AUDIT.md,
  DEPLOYMENT.md, SECURITY.md or this log.
- Re-checked for it: live corpus counts on the local full-corpus database match the M9 and
  run-14 numbers (188,028 trials, 218,513 publications, 14,417 entities, 505,238 links,
  173,020 relations, 420,958 nodes, 1,290,557 direct and 110,190 inferred edges). The
  database is now 9.4 GB (7.0 GB in BENCHMARKS section 3, measured before the entity rebuild).
- **Checks:** backend `uv run pytest` → 184 passed; ruff, ruff format, mypy, `alembic check`
  → clean. Frontend lint and typecheck → clean; vitest → 29 passed; build → ok; Playwright
  → 26 passed. CI on GitHub passing on `main`.

## Measured results (dev corpus, 4,653 trials)
| metric | value | source |
|---|---|---|
| hybrid_minilm P@10 / nDCG@10, test split | 0.924 / 0.897 | benchmarks/results/eval-test.json |
| lexical P@10 / nDCG@10, test split | 0.914 / 0.925 | same |
| HTTP warm p95, hybrid, concurrency 1 / 4 | 43.1 ms / 103.3 ms | benchmarks/results/latency-all-c*.json |
| first semantic request after process start | 6.1 s (model load) | manual, 2026-12-25 |
| entities: diseases / drugs / targets | 1,200 / 1,119 / 821 | enrichment run 9, docs/data-quality-dev.md |
| trial–entity links: condition / intervention / gene mention | 9,578 / 5,026 / 1,164 | same |
| relations: drug targets / target–disease associations | 2,235 / 32,101 | same |
| publications stored / publication–entity links | 7,371 / 10,842 | same |
| trials with ≥1 entity link | 4,505 of 4,653 | same |
| gene-mention link precision, audit 2 | 74/75 (Wilson 95%: 0.93–1.00) | docs/ENTITY_LINK_AUDIT.md |
| graph: nodes / direct edges / inferred edges | 15,164 / 68,582 / 7,224 | `/graph/stats`, build 1 |
| v2 held-out test nDCG@10, hybrid_minilm → +entities | 0.668 → 0.803 (p < 0.001) | benchmarks/results/eval-v2-test.json |
| v2 held-out test P@10, hybrid_minilm+ent | 0.809 | same |
| graph endpoints warm p95 (neighbours / subgraph / paths) | 4.1 / 34.4 / ≤ 27.5 ms | benchmarks/results/latency-graph-c1.json |

The roadmap targets (50k+ trials, 100k+ entities, 250k+ relationships, P@10 ≥ 0.80 and
P95 < 500 ms at that scale) are **not yet met or measured**.

## Measured results (full corpus, 188,028 trials, M9; entities from run 14)
| metric | value | source |
|---|---|---|
| trials / publications | 188,028 / 218,513 | `/statistics` |
| entities: diseases / drugs / targets | 4,842 / 7,431 / 2,144 (14,417) | enrichment run 14 |
| trial–entity links / entity relations | 505,238 / 173,020 | same |
| graph: nodes / direct edges / inferred edges | 420,958 / 1,290,557 / 110,190 | graph build after run 14 |
| hybrid_minilm+ent P@10 / nDCG@10, v1 (42 q) | 0.969 / 0.910 | benchmarks/results/eval-full-v1.json |
| hybrid_minilm+ent P@10 / nDCG@10, v2 (30 q) | 0.967 / 0.898 | benchmarks/results/eval-full-v2.json |
| HTTP warm p95, hybrid + entities, concurrency 1 / 4 | 292 ms / 438 ms | benchmarks/results/latency-full-entities-c*.json |
| HTTP warm p95, lexical / semantic, concurrency 1 | 233 ms / 28 ms | benchmarks/results/latency-full-c1.json |
| graph endpoints warm p95 (neighbours / subgraph / paths) | 10 / 83 / ≤ 302 ms | benchmarks/results/latency-graph-full-c1.json |
| first hybrid request after API start | 0.53 s (model preloaded) | manual, 2026-12-25 |
| entity link precision, audit 3 (run 13, all methods) | 220/225 (Wilson 95%: 0.95–0.99) | docs/ENTITY_LINK_AUDIT.md |
| `symbol_synonym` / `symbol_exact` precision, audit 4 (run 14) | 47/50 / 47/50 (Wilson 95%: 0.84–0.98 each) | same |

**Roadmap targets**, as measured:
- **50k+ trials: met** (188,028).
- **P@10 ≥ 0.80: met** by every system except semantic-only on v2. This rests on
  rule-based labels plus AI review, on queries whose test splits were already used, and
  P@10 is easy at this scale (BENCHMARKS section 1c).
- **P95 < 500 ms: met** for every search mode at concurrency 1 and 4, and for the graph
  endpoints, on one machine with one API worker.
- **100k+ entities: not met.** 14,417 biomedical entities are stored. Only entities that
  trials link to are kept (ADR 0005); the resolver knows far more terms (273k drug names
  cached) but storing them would add entities nothing uses. Counting trials and
  publications as graph nodes gives 420,958, which is not what the target means.
- **250k+ relationships: met for graph edges, not for entity–entity relations.** There are
  1.29M direct edges: trial–entity links, citations, publication–disease and entity
  relations. Source-asserted entity–entity relations number 173,020, after dropping 692k
  text-mining-only or trial-only associations, which was deliberate.

## Technical decisions
- ADR 0001: sync SQLAlchemy + psycopg 3.
- ADR 0002: weighted tsvector + IDF-weighted `ts_rank` instead of an external engine.
- ADR 0003: default embedding model all-MiniLM-L6-v2 (chosen on dev; bge-small was slightly
  better on test, but the difference is not significant, so the default was not changed).
- ADR 0004: RRF k=60, equal weights; hybrid stays the default mode.
- TypeScript pinned to 6.0.x: TS 7 is not yet supported by typescript-eslint.
- Postgres 18 images mount the volume at `/var/lib/postgresql`.
- MedCPT excluded from the model comparison (licence "other", not reviewed).
- ADR 0006: knowledge graph as a derived edge table in PostgreSQL, BFS traversal in Python
  with batched SQL per level; inferred edges are stored, flagged, and off by default.
- ADR 0007: entity-aware ranking as one more rank-fused list, scaled by query coverage;
  default on after the held-out v2 test.
- ADR 0008: SSD planner costs, `/statistics` cache keyed on write counters, model preload,
  opt-in HNSW rebuild for bulk loads; two-stage lexical ranking deferred.
- ADR 0005: identifier-first entity resolution, exact matches only and verified locally;
  gene mentions need specificity or corroboration; associations need non-text-mining
  evidence; only entities that trials need are stored.

## Known issues / blockers
- Relevance labels (v1 and v2) are rule-based plus AI review, not expert-reviewed. Both
  test splits have now been used: the v1 test twice (M5, and the M7 no-regression check),
  and the v2 test once. Further retrieval changes need another held-out set.
- Hybrid still loses to lexical on precise variant queries (HER2-low, KRAS G12D). The
  entity signal does not cover variants, because there are no variant entities.
- Entity-aware ranking:
  - Drug classes without a gene alias ("anti-amyloid", "tyrosine kinase") are not
    recognized.
  - "SGLT2 inhibitor heart failure" got worse (lexical nDCG@10 0.49 → 0.37).
  - The list of target aliases that are also English words (`ENGLISH_COLLISIONS`, 240
    words) must be regenerated after each `enrich entities`
    (`scripts/english_collisions.py --write`).
- Knowledge graph:
  - Publication `about` edges reach only diseases: drugs and targets have no MeSH xrefs.
  - `graph build` must be re-run after every `enrich entities` (`/graph/stats` shows the
    build time).
  - The PDCD1–NSCLC association is missing because only non-text-mining Open Targets
    evidence is kept.
- Entity resolution recall gaps (docs/data-quality-dev.md): 1,710 intervention names are
  unresolved, mostly regimens (FOLFIRINOX), formulations (nab-paclitaxel) and non-drug
  interventions, plus 602 condition names without MeSH. One known wrong split link remains
  (HSV-tk). The run 9 precision of `name_split_unique` (100 links) was not re-measured on a
  fresh sample.
- Target–disease associations are fetched only for diseases linked to trials (32,101 kept,
  149,395 dropped as text-mining or clinical-precedence only). The 250k relationship
  target is not met (68,582 direct graph edges on the dev corpus), and will not be met by
  adding weak edges.
- `.env.example` NCBI variables are Compose-level names (mapped to `TRIALGRAPH_NCBI_*` in
  docker-compose.yml). Local runs need the prefixed names; the file now says so.
- **Found at full scale (M9), not fixed:**
  - The query "AD" scores 0 for every system: "AD-221"-style product codes tokenize to
    "ad". It is a used test query, so a fix needs new held-out abbreviation queries.
  - Gene synonyms: fixed after M9 by mechanism validation (see "M9 follow-up"). That fix
    drops correct synonyms that no drug's mechanism confirms: about 1,050 links, such as
    CD8, PD-L2 and NKG2D.
  - Approved gene symbols that are short or code-like are linked without corroboration and
    collide with product codes and abbreviations (PEX10, CR1, PI3; audit 4,
    `symbol_exact` 47/50).
  - Graph path search p95 ≈ 300 ms (hub expansion).
  - `/statistics` takes about 5 s on the first request after any database write.
  - BGE-small and PubMedBERT embeddings cover only the 9,869 dev chunks.
  - Corpus selection: trials that started before 2008 come only from the dev profile, so
    the start-year chart jumps at 2008. That reflects the selection, not the registry.
- **Frontend gaps:**
  - The e2e tests need a populated database, so CI runs only the mocked page tests.
  - Accessibility is covered by automated checks (axe) and keyboard tests only; no
    screen-reader testing has been done. Double-click expansion on the canvas has a
    keyboard equivalent (node list, then Expand), but the canvas itself is not focusable.
- **Deployment gaps** (docs/SECURITY.md):
  - There is no TLS in the shipped nginx config, and no public deployment has been made
    (docs/DEPLOYMENT.md lists what was not verified).
  - Rate limiting lives in nginx only; the development compose file publishes the API
    port without it.
  - CI does not run the dependency audits.
  - Light mode only.
  - "Most studied genes" counts trials via drug mechanisms, so drugs acting on gene
    families (taxanes on tubulins) fill much of the top 15. This is accurate, but less
    informative than it could be.
- ClinicalTrials.gov terms page is JS-rendered and was not machine-verified. Re-read it
  before any redistribution of data (docs/DATA_SOURCES.md).

## Next actions
- The prioritized list is in docs/FINAL_ANALYSIS.md ("Recommended next steps"). In short:
- Gene-mention recall: decide whether CD-marker tokens (CD8, CD138) may skip mechanism
  validation, and whether short approved symbols need corroboration. Either change needs
  a fresh audit seed, because audit 4 suggested both.
- Before further retrieval changes: write a new held-out query set (including
  abbreviations such as "AD") and, ideally, have labels checked by a person with domain
  knowledge.
