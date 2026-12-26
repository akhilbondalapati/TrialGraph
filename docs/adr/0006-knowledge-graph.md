# ADR 0006: Knowledge graph as a derived edge table in PostgreSQL

- Status: accepted
- Date: 2026-12-25
- Milestone: M7

## Context

M6 stored trial–entity links, publication–entity links and source-asserted entity
relations in separate tables, each with its own provenance columns. The graph features
(neighbourhood, bounded multi-hop expansion, shortest paths, type filters) need one uniform
view of "what is connected to what, why, and how sure are we". The corpus is small today
(~15k nodes, ~70k edges) and is planned to grow about 10× in M9.

Options considered:

1. **A graph database** (Neo4j, Apache AGE). Native traversal, but it adds a second
   datastore to run, back up and keep in sync, for a graph that fits easily in Postgres.
2. **A SQL view over the source tables.** Never stale, but every traversal step would union
   seven sources, and the traversal queries would have to know each table's shape.
3. **An in-process adjacency list.** Fastest traversal, but each API worker holds its own
   copy, and the copy has to be invalidated whenever the data is rebuilt.
4. **A derived, materialized edge table in Postgres** (`graph_edges` + `graph_nodes`),
   rebuilt from the source tables by `trialgraph graph build`.

## Decision

Option 4.

- **Nodes** are keyed by a stable, type-prefixed public id: `trial:NCT04303780`,
  `disease:MONDO_0005061`, `disease:MESH:D009103`, `drug:CHEMBL3137343`,
  `target:ENSG00000133703`, `publication:32955176`. The key is what the API accepts and
  returns; internal integer ids never leave the server.
- **Edges** are stored once, in their natural direction, and traversed in both directions.
  Every edge has `predicate`, `inferred`, `confidence`, an optional `weight`, the source
  (`ctgov`, `pubmed`, `opentargets`, or `trialgraph` for derived edges), the source release,
  the method or rule that produced it, a `provenance` object (source field, source value,
  ingestion run) and an `evidence` list.

| predicate | from → to | source | direct? | confidence | weight |
|---|---|---|---|---|---|
| `studies` | trial → disease | ClinicalTrials.gov condition | direct | resolution confidence (ADR 0005) | – |
| `tests` | trial → drug | ClinicalTrials.gov intervention | direct | resolution confidence | – |
| `mentions` | trial → target | ClinicalTrials.gov title / keyword | direct | resolution confidence | – |
| `cites` | trial → publication | ClinicalTrials.gov reference | direct | 1.0 | – |
| `about` | publication → entity | PubMed MeSH heading = entity MeSH xref | direct | 1.0 | – |
| `targets` | drug → target | Open Targets / ChEMBL mechanism of action | direct | 1.0 | – |
| `associated_with` | target → disease | Open Targets association | direct | 1.0 | association score |
| `investigated_for` | drug → disease | derived: ≥1 trial tests the drug and studies the disease | **inferred** | max over trials of min(link confidences) | number of trials |

- **"Direct" means asserted by a source record**; it says nothing about biological truth.
  `associated_with` keeps Open Targets' own score as the weight. It is not re-scored here.
- **Only one inferred edge type exists**, and it is a registry fact, not a biological claim.
  `investigated_for` says "these trials list both", with the NCT ids as evidence. It does
  not say the drug treats the disease. No edge is created by chaining biology
  (drug → target → disease): that is shown as a path of direct edges, never collapsed into
  a new edge.
- **Inferred edges are excluded by default** on every endpoint (`include_inferred=false`).
  Paths report `all_direct` so a client can tell a path of source assertions from one that
  uses a derived edge.
- **Traversal runs in Python over batched SQL**, one query per BFS level, with:
  - a visited set (no cycles);
  - a per-node fan-out limit for expansion (hubs such as "breast neoplasm", 598 trials).
    Since M8 the limit interleaves relationship types: the best edge of each predicate,
    then the second best of each, and so on. Ranking purely by strength let 32k scored
    disease associations crowd out a gene's drugs and trials (found in the explorer on
    KRAS);
  - node and scanned-edge budgets;
  - flags in the response whenever a limit was hit (`truncated`, `capped`).
  A path search that hit a limit reports `exhaustive: false`, so "no path found" is never
  presented as "no path exists" unless the search was complete.
- **The rebuild is one transaction.** Readers keep seeing the previous graph until it
  commits. Each build is recorded in `graph_builds` with counts and timing.

## Consequences

- One more derived artefact to keep fresh. `graph build` must run after
  `enrich entities`; the API reports the build id and time on `/graph/stats`, so
  staleness is visible.
- Traversal cost grows with frontier size, not graph size. Hubs are handled by fan-out
  limits rather than by deleting high-degree nodes.
- The edge table repeats data from the source tables (about 70k rows today). That is
  acceptable at this scale; the source tables stay the system of record.
- Moving to a graph database later would only replace `app/graph/traverse.py`: node keys
  and response shapes do not depend on the storage.

## Measured (2026-12-25, dev corpus, build 1)

- `graph build`: 1.3 s. 15,164 nodes and 75,806 edges, of which 68,582 are direct (source
  asserted) and 7,224 inferred (`investigated_for`). 118 trials have no entity links and so
  are isolated nodes.
- Warm p95 latency, HTTP, concurrency 1, 30 random nodes or pairs per kind, hubs included
  (docs/BENCHMARKS.md, section 2b):
  - neighbours 4.1 ms;
  - subgraph 34.4 ms (max 118 ms);
  - paths 11–28 ms (max 111 ms).
  Every path search finished within the default exploration budget.
- **Gap**: publication `about` edges reach only diseases. Open Targets drugs and targets
  carry no MeSH xrefs, so a paper's MeSH chemical and gene headings are not linked yet.
