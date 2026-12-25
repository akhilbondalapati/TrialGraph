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

## Key decisions (details in `docs/adr/`)

| Area | Decision | Why |
|---|---|---|
| Canonical store | PostgreSQL only (Neo4j optional, not adopted unless benchmarks justify it) | One source of truth; FTS, vectors and recursive CTEs in one transactionally consistent DB |
| DB access | SQLAlchemy 2.0 (sync) + psycopg 3, FastAPI threadpool | Simpler code and tests; workload is DB-bound with short queries; query embedding is CPU-bound anyway |
| Lexical | Weighted `tsvector` maintained by trigger, GIN index | Field weighting (title > conditions/interventions > summary) and exact biomedical token matching |
| Semantic | sentence-transformers, local models, pgvector HNSW partial index per model | No paid APIs; model version tracked; multiple models can coexist for evaluation |
| Fusion | Reciprocal Rank Fusion (k=60); entity-linked trials fused as one more ranked list, weighted by query coverage (ADR 0007) | Score-scale free; robust; every entity match is reported back to the user |
| Graph | Derived edge table rebuilt from normalized tables + enrichment sources; BFS traversal in Python with one batched query per level (ADR 0006) | Reproducible; every edge carries evidence and a direct/inferred flag; fan-out, node, edge and exploration limits are reported, never silent |
