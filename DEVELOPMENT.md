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
| 6 | PubMed / Open Targets enrichment, entity resolution | ✅ done (entity-aware search boosts deferred to M7, see below) |
| 7 | Knowledge graph + API | ✅ done (graph-enhanced retrieval measured on a new held-out set) |
| 8 | Frontend | ✅ done |
| 9 | Scaling and optimization | ⏳ next |
| 10 | see docs/ROADMAP.md | not started |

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
- ADR 0005: identifier-first entity resolution, exact matches only and verified locally;
  gene mentions need specificity or corroboration; associations need non-text-mining
  evidence; only entities that trials need are stored.

## Known issues / blockers
- **No GitHub remote:** all commits are local. Creating a repository and pushing needs the
  owner's decision (visibility, account), and commits carry the author's email.
- CI workflow has not run on GitHub yet.
- Relevance labels (v1 and v2) are rule-based plus AI review, not expert-reviewed. Both
  test splits have now been used: the v1 test twice (M5, and the M7 no-regression check),
  and the v2 test once. Further retrieval changes need another held-out set.
- Hybrid still loses to lexical on precise variant queries (HER2-low, KRAS G12D). The
  entity signal does not cover variants, because there are no variant entities.
- Entity-aware ranking:
  - Drug classes without a gene alias ("anti-amyloid", "tyrosine kinase") are not
    recognized.
  - "SGLT2 inhibitor heart failure" got worse (lexical nDCG@10 0.49 → 0.37).
  - The list of target aliases that are also English words (`ENGLISH_COLLISIONS`, 97
    words) comes from the dev entity set and must be regenerated when the corpus grows.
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
- The model loads on the first semantic request (6.1 s). Preloading at startup is planned
  for M9.
- **Frontend gaps:**
  - No Playwright end-to-end tests yet (M10); page tests mock the API.
  - The accessibility pass (M10) has not been done. The graph canvas has text
    alternatives, but the explorer is not fully usable by keyboard alone (no
    keyboard-driven expansion).
  - Light mode only.
  - `/statistics` is uncached (87 ms).
  - "Most studied genes" counts trials via drug mechanisms, so drugs acting on gene
    families (taxanes on tubulins) fill much of the top 15. This is accurate, but less
    informative than it could be.
- ClinicalTrials.gov terms page is JS-rendered and was not machine-verified. Re-read it
  before any redistribution of data (docs/DATA_SOURCES.md).

## Next actions
- M9: scale to ≥50k trials (`ingest full`), then re-run enrichment, the graph build and
  every benchmark. That includes regenerating `ENGLISH_COLLISIONS` and checking the
  frontend at that size (facets, `/statistics` latency, graph hub limits).
