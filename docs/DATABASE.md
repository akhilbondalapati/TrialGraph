# Database design

PostgreSQL is the single source of truth. Derived structures (tsvector, embeddings, graph
edges) are rebuildable from normalized tables, which are rebuildable from raw payloads.

```mermaid
erDiagram
  data_sources ||--o{ ingestion_runs : has
  ingestion_runs ||--o{ trials : "last wrote"
  organizations ||--o{ trials : "lead sponsor"
  trials ||--|| trial_source_records : "raw payload"
  trials ||--o{ trial_sponsors : ""
  organizations ||--o{ trial_sponsors : ""
  trials ||--o{ trial_conditions : ""
  trials ||--o{ trial_interventions : ""
  trials ||--o{ trial_mesh_terms : ""
  trials ||--o{ trial_locations : ""
  trials ||--o{ trial_outcomes : ""
  trials ||--o{ trial_references : "PMIDs"
```

## Decisions
- **Natural key for trials.** `nct_id` is stable and public; using it as the PK makes upserts
  and cross-source joins trivial.
- **Replace-on-change child rows.** When a trial's content hash changes, its child rows are
  deleted and re-inserted in the same transaction. Diffing child collections would save writes
  but add complexity for no benefit at this change rate.
- **Content hash** excludes the API's daily version stamp; unchanged records are skipped.
- **Raw + normalized.** `trial_source_records.payload` (JSONB, TOAST-compressed) preserves the
  original record (minus contact PII); dates keep raw strings and ACTUAL/ESTIMATED types in
  `dates_raw` alongside parsed `date` columns.
- **Denormalized arrays on `trials`** (`condition_names`, `intervention_names`, `mesh_terms`,
  `countries`): the tsvector trigger needs them without joins, and `countries` (GIN) makes the
  country filter an index lookup.
- **Weighted tsvector maintained by trigger**: A = titles/acronym/NCT id, B = conditions,
  interventions, keywords, MeSH terms, C = brief summary, D = detailed description (first 20k
  chars). Eligibility criteria are deliberately not indexed: they are dominated by negations
  ("no prior KRAS inhibitor") that would create false lexical matches.
- **No guessed lengths on registry free text.** Migration 0003 widened columns after a real
  record exceeded a guessed limit; enum-like codes keep short `varchar`.
