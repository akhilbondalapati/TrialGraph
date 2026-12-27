# Architecture

TrialGraph is a single PostgreSQL-centred system. PostgreSQL is the canonical store for
trials, entities, relationships, publications and embeddings; every derived structure
(full-text vectors, embeddings, graph edges) can be rebuilt from the normalized tables, and
the normalized tables can be rebuilt from the retained raw source payloads.

```mermaid
flowchart LR
  subgraph Sources
    CT[ClinicalTrials.gov API v2]
    PM[NCBI E-utilities / PubMed]
    OT[Open Targets Platform GraphQL]
  end
  subgraph Ingestion["backend/app/ingestion"]
    HC[Retrying HTTP client<br/>backoff + rate limit]
    V[Pydantic validation]
    N[Normalizer]
    L[Idempotent loader<br/>content-hash skip]
  end
  subgraph PG[PostgreSQL + pgvector]
    RAW[(raw source records)]
    REL[(trials, conditions,<br/>interventions, locations…)]
    ENT[(entities, aliases, xrefs)]
    EDGE[(relationships + evidence)]
    FTS[(weighted tsvector + GIN)]
    EMB[(embeddings + HNSW)]
  end
  CT & PM & OT --> HC --> V --> N --> L
  L --> RAW & REL & ENT
  REL --> FTS
  REL --> EMB
  REL & ENT --> EDGE
  EDGE --> GRAPH[(graph_nodes / graph_edges<br/>derived, rebuilt by graph build)]
  API[FastAPI /api/v1] --> PG
  WEB[React + Vite UI] --> API
```

How it runs in production (containers, ports, volumes, where TLS goes) is in
[`DEPLOYMENT.md`](DEPLOYMENT.md#topology).

## Data pipeline: what each command writes

Every stage is a `trialgraph` CLI command, run by an operator; nothing runs on a schedule
by itself. Each stage reads only what earlier stages stored, so any stage can be re-run on
its own.

```mermaid
flowchart LR
  CT([ClinicalTrials.gov API v2]) --> ING["ingest dev | full |<br/>incremental | resume"]
  ING --> T1[(raw payloads, trials,<br/>child tables, runs)]
  ING --> T2[(lexeme_stats, corpus_stats<br/>IDF for lexical ranking)]
  T1 --> EMB["embed --model …"] --> T4[(trial_embeddings<br/>HNSW index per model)]
  T1 --> PUB["enrich publications"]
  NCBI([NCBI E-utilities]) --> PUB --> T3[(publications)]
  T1 & T3 --> ENR["enrich entities"]
  OT([Open Targets GraphQL]) --> ENR
  ENR --> T5[(entities, aliases, xrefs,<br/>trial + publication links,<br/>entity_relations,<br/>resolution_cache)]
  T1 & T3 & T5 --> GB["graph build"] --> T6[(graph_nodes,<br/>graph_edges, graph_builds)]
```

After new or changed trials, run `enrich publications`, `embed`, `enrich entities` and then
`graph build`, in that order; `graph build` must follow every `enrich entities`.
[`DEPLOYMENT.md`](DEPLOYMENT.md#load-data) has the commands.

- **Idempotent.** Ingestion skips records whose content hash is unchanged; `embed`
  re-encodes only chunks whose text changed; `enrich publications` fetches only PMIDs not
  yet stored; `enrich entities` caches Open Targets answers per release; `graph build`
  replaces the graph in one transaction.
- **Provenance.** Each trial keeps its raw payload and the run that last wrote it; each
  entity link keeps its method, confidence, source field and the exact string resolved;
  each graph edge keeps its source, release, rule and evidence ids.
- **Stale is visible, not silent.** `/graph/stats` reports when the graph was built, and
  `/ready` reports the migration revision.

### Ingestion run lifecycle

```mermaid
stateDiagram-v2
  [*] --> running: ingest dev | full | incremental
  running --> succeeded: last page loaded
  running --> failed: error, message and stats kept on the run
  running --> interrupted: process killed, status still running
  failed --> running: ingest resume
  interrupted --> running: ingest resume
  succeeded --> [*]
  note right of running
    Each page is validated and loaded, and its rows
    commit together with the checkpoint (page token).
    Resume restarts from the last checkpoint.
  end note
```

A crash loses at most the page in flight: `ingest resume` starts from the last committed
checkpoint, and records already loaded are skipped by their hash. A successful run stores a
watermark (the newest `LastUpdatePostDate` it saw); `ingest incremental` fetches studies
updated since the newest watermark, minus an overlap.

### Entity resolution (ADR 0005)

```mermaid
flowchart LR
  IN[condition, intervention<br/>or title token] --> MESH{MeSH<br/>descriptor?}
  MESH -- yes --> XREF{Open Targets<br/>disease with that<br/>MeSH xref?}
  XREF -- yes --> L1[disease link<br/>mesh_xref, 1.0]
  XREF -- no --> L2[entity MESH:D…]
  MESH -- no --> CAND[normalize text,<br/>Open Targets mapIds<br/>candidates, cached]
  CAND --> EXACT{exact name,<br/>one entity?}
  EXACT -- no --> UN[unresolved,<br/>counted in run stats]
  EXACT -- drug, disease --> L3[link with method<br/>and confidence]
  EXACT -- gene token --> GENE{gene rules<br/>pass?}
  GENE -- yes --> L3
  GENE -- no --> UN
```

- **Exact** means the normalized text (case, dashes, dose and route words, combinations
  split) equals one of the candidate's own names, synonyms, trade names or symbols. There
  is no fuzzy matching, and several matching entities leave the input unresolved.
- **Gene rules:** the token is not a clinical abbreviation (AD, MS, CT…), and it is an
  approved symbol containing a digit, or a synonym that drug mechanisms confirm in at
  least 2 trials, or it is corroborated by a linked drug's mechanism.

Relations between entities come only from sources: ChEMBL mechanisms (`drug targets
target`) and Open Targets direct association scores (`target associated_with disease`),
kept only when at least one datasource is not text mining.

## API request path

```mermaid
flowchart TB
  B[Browser] -- "/api, /health, /ready" --> RL
  B -- "pages and assets" --> ST
  subgraph NG["nginx, web container, port 80"]
    RL[rate limit per client IP<br/>10 r/s, burst 40, JSON 429] --> PX[proxy to api:8000]
    ST[static build, SPA fallback,<br/>CSP and security headers]
  end
  PX --> MW
  subgraph UV["uvicorn, 2 workers, api container"]
    MW[middleware, outermost first:<br/>request id, NUL check, security headers,<br/>500 envelope → GZip → CORS, GET only] --> R[router /api/v1:<br/>parameter bounds, else 422] --> SVC[search, graph and<br/>trials services]
  end
  SVC --> DB[(PostgreSQL<br/>statement_timeout 5 s)]
```

Every API response, errors included, carries an `X-Request-ID`, and every error uses one
JSON envelope; nginx's 429 uses the same envelope. The security review behind these layers is in
[`SECURITY.md`](SECURITY.md).

## Search request lifecycle

```mermaid
sequenceDiagram
  participant UI
  participant API as FastAPI
  participant QP as Query parser
  participant LEX as Lexical (tsvector)
  participant SEM as Semantic (pgvector HNSW)
  participant FUSE as RRF + boosts
  UI->>API: GET /api/v1/search?q=...&phase=...
  API->>QP: extract phase/status/location, recognize entities (exact aliases)
  QP-->>API: free text + structured filters + entities + coverage
  par shared filters applied in both retrievers
    API->>LEX: top-N candidates
    API->>SEM: top-N candidates (query embedding cached)
  end
  API->>FUSE: fuse mode ranks with entity-linked trial list (coverage-weighted RRF)
  FUSE-->>API: ranked ids + explanations
  API->>API: hydrate page (single batched query per table, no N+1)
  API-->>UI: results, facets, explanations
```

## Graph traversal (ADR 0006)

`graph build` materializes `graph_nodes` and `graph_edges`; the API only reads them. Each
traversal is breadth-first with one batched SQL query per level, treats edges as
undirected, and skips inferred edges unless `include_inferred=true`.

```mermaid
flowchart TB
  REQ["GET /graph/subgraph?node=…&depth=…"] --> SEED[validate node key<br/>type:id, else 422]
  SEED --> LVL[next level: one query fetches the top<br/>per_node edges of every frontier node]
  LVL --> VIS{neighbour<br/>already visited?}
  VIS -- yes --> KEEP[keep the edge only<br/>no cycle]
  VIS -- no --> BUD{node budget left?}
  BUD -- yes --> ADD[add node to the next frontier]
  BUD -- no --> TRN[stop: truncated_nodes = true]
  ADD & KEEP --> MORE{depth reached or<br/>frontier empty?}
  MORE -- no --> LVL
  MORE -- yes --> CLOSE[add edges among kept nodes<br/>up to max_edges, else truncated_edges]
  TRN --> CLOSE
  CLOSE --> RESP[nodes, edges, per-node fan-out caps,<br/>truncation flags]
```

`/graph/path` runs a bidirectional BFS, always expanding the smaller frontier, within a
budget of explored edges; it returns every shortest path up to the limit, direct-only paths
first, and says whether the search was exhaustive. Any limit that was hit is reported in
the response, so a truncated answer is never shown as complete.

## Frontend (`frontend/src`)

```mermaid
flowchart LR
  URL[URL search params<br/>query, mode, filters, node, path ends] --> PAGE[Page component]
  PAGE --> HOOKS[api/hooks.ts<br/>TanStack Query, one hook per endpoint]
  HOOKS --> CLIENT[api/client.ts<br/>typed fetch, error envelope]
  CLIENT --> API[FastAPI /api/v1]
  TYPES[api/schema.ts<br/>generated by trialgraph api-types] -.types.-> HOOKS
  PAGE --> CY[GraphCanvas<br/>Cytoscape.js, lazy chunk]
  PAGE --> RC[charts.tsx<br/>Recharts, lazy chunk]
```

| Route | Page | Endpoints |
|---|---|---|
| `/` | Search workspace | `/search` |
| `/trials/:nct` | Trial detail | `/trials/{nct}`, `/trials/{nct}/entities` |
| `/graph?node=…` | Graph explorer, neighbourhood | `/graph/subgraph`, `/graph/neighbors`, `/entities`, `/entities/{type}/{id}` |
| `/graph?view=path&from=…&to=…` | Graph explorer, connection | `/graph/path` |
| `/analytics` | Corpus analytics | `/statistics`, `/graph/stats` |

- **State in the URL.** Every view can be reproduced from its URL; TanStack Query caches
  by the full parameter set.
- **Generated types.** `trialgraph api-types` renders the response schemas to TypeScript;
  `backend/tests/test_api_types.py` fails if the committed file is stale, and test fixtures
  are typed against it.
- **The canvas is never the only view.** The explorer lists every node and each selected
  node's connections as text; every chart has a table view.
- **Node identity** is colour plus shape, from a palette validated for colour-vision
  deficiency (`src/lib/graph.ts`).

## Key decisions (details in `docs/adr/`)

| Area | Decision | Why |
|---|---|---|
| Canonical store | PostgreSQL only (Neo4j optional, not adopted unless benchmarks justify it) | One source of truth; FTS, vectors and recursive CTEs in one transactionally consistent DB |
| DB access | SQLAlchemy 2.0 (sync) + psycopg 3, FastAPI threadpool | Simpler code and tests; workload is DB-bound with short queries; query embedding is CPU-bound anyway |
| Lexical | Weighted `tsvector` maintained by trigger, GIN index | Field weighting (title > conditions/interventions > summary) and exact biomedical token matching |
| Semantic | sentence-transformers, local models, pgvector HNSW partial index per model | No paid APIs; model version tracked; multiple models can coexist for evaluation |
| Fusion | Reciprocal Rank Fusion (k=60); entity-linked trials fused as one more ranked list, weighted by query coverage (ADR 0007) | Score-scale free; robust; every entity match is reported back to the user |
| Graph | Derived edge table rebuilt from normalized tables + enrichment sources; BFS traversal in Python with one batched query per level (ADR 0006) | Reproducible; every edge carries evidence and a direct/inferred flag; fan-out, node, edge and exploration limits are reported, never silent |
