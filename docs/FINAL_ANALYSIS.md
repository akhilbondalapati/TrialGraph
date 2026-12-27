# Final analysis

What TrialGraph set out to do, what was built, how well it works by measurement, where it
falls short, and what to do next. Written 2026-12-26 at the end of milestone M10.

Every number here comes from a file in this repository: [`BENCHMARKS.md`](BENCHMARKS.md),
[`ENTITY_LINK_AUDIT.md`](ENTITY_LINK_AUDIT.md), [`DEPLOYMENT.md`](DEPLOYMENT.md),
[`SECURITY.md`](SECURITY.md) or the milestone log in [`../DEVELOPMENT.md`](../DEVELOPMENT.md),
each with the command that produced it. The corpus counts and the check results were
re-run on 2026-12-26 for this document.

**How this was built and judged.** The code was written with Claude Code (Claude Opus 5.5),
and every commit made with it says so in a `Co-Authored-By` trailer (merge commits made on
GitHub's website do not carry one). The relevance labels and the entity-link audits were reviewed by
Claude as well, not by a person with domain knowledge. That is the largest caveat on the
quality numbers below.

TrialGraph is a research tool over public registry and literature data. Nothing in it, or
in this analysis, is medical advice.

## Summary

- **It works end to end at the target scale.** 188,028 ClinicalTrials.gov trials, 218,513
  PubMed records and 14,417 Open Targets entities are searchable through a hybrid search
  API, a knowledge graph and a web app. Every search mode answers within 500 ms at the 95th
  percentile on one laptop, with one API worker.
- **Lexical search carries most of the quality.** A field-weighted, IDF-aware PostgreSQL
  full-text ranker beats stock full-text search on the development corpus (p < 0.05 on both
  splits). Embeddings alone are significantly worse than it at every scale, and plain
  hybrid fusion could not be told apart from it.
- **The biggest measured gain came from linking entities.** Adding trials linked to the
  drugs, genes and diseases recognized in a query raised nDCG@10 by about 0.13 on a held-out
  set of brand-name, drug-class and lay-term queries (p < 0.001). It had no measurable
  effect, in either direction, on the general query set.
- **The links are precise because they are conservative.** In the full-corpus audit, 220 of
  225 sampled links were correct (Wilson 95%: 0.95–0.99). The cost is recall: no fuzzy matching, and gene synonyms
  that no drug mechanism confirms are dropped (about 1,050 correct links).
- **Of the five numeric targets, three are met (trials, P@10, latency).** The entity count
  is not, and the relationship count is met only by counting every graph edge. Both follow
  from not storing entities or associations that nothing supports (see the scorecard).
- **The precision numbers rest on AI-reviewed labels and test splits that have been used.**
  Before they are quoted outside this project, they need a fresh held-out query set judged
  by people with domain knowledge.

## What was built

| Area | What it is | Milestone |
|---|---|---|
| Ingestion | ClinicalTrials.gov API v2 client with retries, rate limits, page checkpoints, resume, incremental runs; raw payloads kept; idempotent by content hash | M2 |
| Lexical search | Weighted `tsvector` (title > conditions, interventions, MeSH > summary > description), IDF-weighted ranking, query parsing for phase, status and location, shared filters | M3 |
| Semantic search | Local sentence-transformers models, pgvector HNSW per model, chunked trial text, filtered iterative scans; three models compared | M4 |
| Hybrid search | Reciprocal rank fusion with per-result explanations; evaluation framework with graded labels and significance tests | M5 |
| Enrichment | PubMed records for cited PMIDs; Open Targets diseases, drugs, targets, mechanisms and associations; identifier-first entity resolution | M6 |
| Knowledge graph | Derived node and edge tables with evidence on every edge; neighbourhood, bounded subgraph and shortest-path endpoints; entity-aware ranking | M7 |
| Web app | Search workspace, trial detail, graph explorer, analytics dashboard; all state in the URL; a text view beside every canvas and chart | M8 |
| Scale | Full corpus (188k trials), query-plan tuning, caches, cold and warm latency | M9 |
| Production readiness | End-to-end and accessibility tests, security review, deployment guide verified in Docker with the dev corpus, architecture diagrams, this analysis | M10 |

The design is one PostgreSQL database with pgvector ([`ARCHITECTURE.md`](ARCHITECTURE.md),
eight ADRs in [`adr/`](adr/)). Full-text search, vectors and the graph live in the same
database as the source data, and every derived structure can be rebuilt from it. No paid
API or hosted service is needed.

Size, for scale: about 9,400 lines of backend Python and 3,700 of TypeScript, with 2,900
and 1,000 lines of tests (blank lines and comments included); 8 migrations; 88 commits
before this document.

## Targets

| Target | Result | Verdict |
|---|---|---|
| 50,000+ trials | 188,028 | **Met** |
| 100,000+ entities | 14,417 biomedical entities (4,842 diseases, 7,431 drugs, 2,144 targets) | **Not met**, by design: only entities that trials link to are stored (ADR 0005). The resolver saw far more names (273k drug names cached). Counting trials and publications as graph nodes gives 420,958, but that is not what the target means |
| 250,000+ relationships | 1,290,557 direct graph edges; 173,020 source-asserted entity–entity relations | **Met for graph edges, not for entity–entity relations.** 692k associations were dropped because their only evidence was text mining or trial records; keeping them would have met the number with co-mentions |
| P@10 ≥ 0.80 | 0.969 (v1, 42 queries) and 0.967 (v2, 30 queries) for the default mode at full scale; 0.809 on the v2 held-out test at dev scale | **Met, with weak evidence**: AI-reviewed labels, used test splits, and at 188k trials most queries have hundreds of relevant trials, which makes P@10 easy |
| P95 < 500 ms | Default mode 292 ms at concurrency 1, 438 ms at concurrency 4; graph endpoints ≤ 302 ms | **Met** on one machine, one worker, 35 queries; the margin at concurrency 4 is small |

## Retrieval quality

### What held up

- **The lexical ranker beats stock PostgreSQL full-text search.** Dev corpus: +0.125
  nDCG@10 on dev (p = 0.049) and +0.089 on test (p = 0.009). Full corpus: +0.068 on the v1
  queries (p = 0.003). This was the most robust result until full scale, where it no
  longer separated on v2 (p = 0.81): with thousands of matching trials, both rankers fill
  the top 10 with relevant ones.
- **Semantic-only search is worse than lexical**: the best model (BGE-small) on both splits
  of the dev corpus (p < 0.05), and MiniLM on both query sets at full scale (−0.13 and −0.21 nDCG@10, p < 0.01). It misses exact drug
  codes, genes and variants that the registry text states verbatim. Semantic search earns
  its place inside hybrid fusion, on lay terms, not on its own.
- **Entity-aware ranking helps the queries it targets.** On the held-out v2 test (22
  queries), the default mode went from 0.668 to 0.803 nDCG@10 (p < 0.001) and P@10 from
  0.718 to 0.809 (p = 0.008). Brand names gained the most: "Leqembi" went from 0.000 to
  1.000 because the registry says lecanemab and the trade name is a ChEMBL alias. At full
  scale the gain on v2 was +0.119 (p = 0.003), with no measurable change on v1.

### What did not

- **Hybrid fusion alone did not beat lexical.** Ahead on dev, slightly behind on test
  (−0.028, p = 0.054), identical at full scale on v1. It loses on precise entity queries
  ("HER2-low breast cancer", "KRAS G12D"), where semantic neighbours outrank exact matches.
  It stayed the default because it helps lay-term queries, and because entity-aware ranking,
  added on top of it, is what moved the numbers.
- **Natural-language questions are the weakest category** for every system (full-scale
  nDCG@10 0.60–0.71). Long questions mix constraints that the parser does not extract with
  words that match too broadly.
- **Abbreviations are fragile.** "AD" scores 0 for every system at full scale: one
  sponsor's product codes ("AD-221") tokenize to "ad" and outrank Alzheimer disease and
  atopic dermatitis trials. It is in a used test split, so no fix was tuned on it.
- **Drug classes without a gene alias are not recognized** ("anti-amyloid monoclonal
  antibody"), and there are no variant entities, so the entity signal cannot help
  "HER2-low" or "KRAS G12D". One targeted query got worse with it: "SGLT2 inhibitor heart
  failure", 0.49 → 0.37.

### How much to trust these numbers

1. **Labels.** Grades come from per-query rules plus a blind review of every pooled top-10
   result the rules graded 0. The reviewer is Claude. Results the rules graded relevant
   were never re-checked, so rule false positives inflate every system alike.
2. **Used splits.** The v1 test split was scored in M5 and again as a no-regression check in
   M7; the v2 test split in M7. The full-scale runs reuse both. None of the full-scale
   numbers is a held-out result.
3. **Small sets.** 42 + 30 queries. Differences under about 0.03 nDCG@10 are not
   distinguishable here.
4. **Not representative.** v2 over-represents the query types the entity signal targets.
   The +0.13 does not transfer to all traffic.
5. **Scale effects.** P@10 near 0.97 at 188k trials means "the top 10 are rarely off-topic",
   not "the ranking is excellent".

## Latency and scale

Full corpus, HTTP, 35 queries, one API worker, warm (BENCHMARKS section 2):

| Mode | p95 at concurrency 1 | p95 at concurrency 4 |
|---|---:|---:|
| Lexical | 233 ms | 326 ms |
| Semantic | 28 ms | 61 ms |
| Hybrid + entities (default) | 292 ms | 438 ms |

Graph endpoints at full scale: neighbours 10 ms, subgraph 83 ms, shortest path up to
302 ms (p95). After a PostgreSQL restart, the first hybrid pass had p95 395 ms.

What made the difference, measured:
- **Planner costs for SSDs.** With PostgreSQL's default `random_page_cost`, broad queries
  switched to sequential scans that read every `tsvector` from TOAST storage. Setting it to
  1.1 (migration 0008) made "cancer" rank in 91 ms instead of 223 ms and count in 26 ms
  instead of 347 ms.
- **Loading the model at startup** cut the first hybrid request from 6.1 s to 0.53 s.
- **Caching `/statistics`** until any table changes: 5.1 s to 2 ms.
- **Rebuilding the vector index once for bulk loads** instead of inserting into it: about
  175 s instead of at least 430 s for 376k chunks.

Where time still goes: lexical ranking computes `ts_rank` for every candidate (about 90 ms
for 40k candidates), path search expands hub nodes with thousands of neighbours, and the
first `/statistics` request after any write takes about 5 s. At concurrency 4 the margin to
500 ms is small (lexical p99 539 ms without entities). More API workers would help; they
were not measured.

The database is now 9.4 GB (7.0 GB before the last entity rebuild). Over 188k trials,
ingestion took about 10 minutes, PubMed over 20 minutes, embeddings 14 minutes on an Apple
GPU, and Open Targets enrichment 1.1–1.6 hours, mostly per-target association queries at
2 requests/s.

## Data and graph quality

- **Entity links, audit 3** (full corpus, 25 random links per method): 220/225 correct.
  Every condition and intervention method was 25/25. Gene mentions were the weak spot:
  synonyms that look like codes collided with trial acronyms and product codes (21/25).
- **The fix, audit 4:** a synonym is kept only when a linked drug's mechanism confirms the
  same synonym-to-gene mapping in at least 2 trials. Kept synonyms: 47/50. Of the dropped
  links, 37/50 were correct, so about 1,050 correct links (CD8, PD-L2, NKG2D…) were lost to
  remove about 370 wrong ones. Approved symbols that look like codes (PEX10, CR1, PI3) are
  still linked without corroboration (47/50).
- **Recall gaps** (dev corpus): 1,710 intervention names stay unresolved, mostly regimens
  (FOLFIRINOX), formulations (nab-paclitaxel) and non-drug interventions, plus 602 condition
  names without MeSH.
- **The graph holds only what sources assert.** 420,958 nodes, 1,290,557 direct edges.
  The one derived edge type, `investigated_for` (110,190 edges), means "these trials list
  both the drug and the disease", is flagged as inferred and is off by default. No edge
  chains biology (drug → target → disease); that is shown as a path of source assertions.
- **Known gaps in the graph:** publication `about` edges reach only diseases, because drugs
  and targets have no MeSH cross-references here; associations whose only evidence is text
  mining are dropped, which removes some well-known ones (PDCD1–NSCLC).

The audits had one reviewer (Claude) and small samples; treat the intervals as rough. They
judge the resolution step only, not the relations, which are taken from Open Targets and
ChEMBL as asserted.

## Engineering quality

Checks on 2026-12-26 (`main` plus this document):

| Check | Result |
|---|---|
| Backend tests (`pytest`, real PostgreSQL) | 184 passed |
| Backend lint, format, types, migrations | ruff, ruff format, mypy, `alembic check`: clean |
| Frontend lint, types, unit tests, build | ESLint and `tsc -b`: clean; Vitest: 29 passed; Vite build: ok |
| End-to-end tests (Playwright, against the full-corpus database) | 26 passed (functional, axe accessibility scans, keyboard, CSP) |
| CI on GitHub | passing on `main`: backend lint, types and tests against a pgvector service container; frontend lint, types, tests and build; `docker compose build`. The end-to-end tests need a loaded database, so CI does not run them |

- **Security** ([`SECURITY.md`](SECURITY.md)): probes with hostile input found 5 API issues,
  all fixed with tests: NUL bytes caused a 500, errors came back as plain text, the request id was
  reflected unvalidated, no security headers were set, free-text filters had no length cap.
  The web app has a strict same-origin content security policy and per-client rate
  limiting. No known vulnerable dependencies and no secrets in the history. This was an
  automated review by an AI model, not a penetration test.
- **Accessibility:** axe-core scans of 8 pages and states, keyboard tests, a skip link,
  focus management, and a text view beside every canvas and chart. No screen-reader session
  or manual audit by a person.
- **Deployment** ([`DEPLOYMENT.md`](DEPLOYMENT.md)): following the guide from empty Docker
  volumes found four bugs a real deployment would have hit, all fixed. Among them: a
  7.24 GB image with unused GPU libraries (now 2.22 GB), and an index build that failed on
  Docker's default shared memory. Backup and restore were exercised, including a failed
  restore and its rollback. Only the 4,653-trial dev corpus was loaded into the Docker
  stack: the 188k-trial corpus and every full-scale number above ran on PostgreSQL
  installed natively. The images were run on arm64 only; CI builds them on x86-64 but
  does not run them. No public host or TLS setup was tested.

## Decisions, in hindsight

**Would keep:**
- **PostgreSQL only.** Full-text search, vectors, the graph and the source data in one
  database kept everything consistent and rebuildable, and it met the latency target at
  188k trials. A graph database was never needed: the deepest query is a bounded
  breadth-first search.
- **Exact, identifier-first entity resolution.** It produced the only large quality gain,
  and its precision is what makes the graph usable. Fuzzy matching would have added links
  the graph would then propagate.
- **Evaluation from the start**, with a protocol: dev and test splits, blind pool review,
  significance tests, one scoring of test. It caught that semantic search was not the
  improvement it looked like, and that the entity signal was.

**Would change:**
- **Build the held-out sets bigger and earlier, and get human judgments.** Both test splits
  were used by M7. Every later change, including the full-scale results, has no clean test.
- **Model variants and drug classes as entities.** The remaining failures on precise
  queries (HER2-low, KRAS G12D, SGLT2 inhibitors) are all things the entity layer cannot
  represent yet.
- **Test the deployment path as early as the API.** The Docker bugs found in M10 had been
  there since the Compose stack and the ML image were written, because the images were
  built and started but never used to load data and search it.

## Recommended next steps

In order of value:

1. **A new held-out query set**, judged by people with domain knowledge, including
   abbreviations ("AD", "RA") and variants. Everything below needs it to be evaluated.
2. **Abbreviation handling**: stop product codes like "AD-221" from matching the bare
   abbreviation, then measure on the new set.
3. **Variant and drug-class entities** (HER2-low, KRAS G12D, SGLT2 inhibitor), from a
   curated public source.
4. **Gene-mention recall**: decide whether CD markers may skip mechanism validation, and
   whether short approved symbols need corroboration. Re-audit with a fresh seed.
5. **Cheaper lexical ranking** (rank only the top few thousand candidates exactly) and a
   cap on hub expansion in path search, to widen the latency margin at concurrency.
6. **Operations**: dependency audits in CI, more than one API worker measured, and a
   deployment on real infrastructure behind TLS.

## Reproducing

The commands behind every number are in [`BENCHMARKS.md`](BENCHMARKS.md#reproduce) and the
milestone log; the deployment steps are in [`DEPLOYMENT.md`](DEPLOYMENT.md). The full
corpus needs a few hours of network time (mostly Open Targets) and about 10 GB of disk.
