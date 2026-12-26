# Benchmarks

Every number here was measured on the date shown and is reproducible from the scripts in
`benchmarks/`. The raw JSON, with run metadata, is in `benchmarks/results/`. Nothing here is
extrapolated to larger corpora.

**Scope.** Sections without "full corpus" in their title use the *development* corpus:
4,653 ClinicalTrials.gov studies from 15 topic queries (`ingest dev`). The full-corpus
sections (M9) use 188,028 studies: the dev corpus plus every interventional drug or
biological study that started in 2008 or later (`ingest full`, 2026-12-25).

Hardware: Apple M3 Pro (11 cores, 18 GB), macOS 26, PostgreSQL 18.7 + pgvector, local
cluster with `shared_buffers=1GB`, `work_mem=64MB`. Single API process (uvicorn, 1 worker).

## 1. Retrieval quality

### Method

- 42 queries in 10 categories (exact drug, exact gene, disease, synonym, natural language,
  multi-entity, phase constraint, geographic, rare term, ambiguous abbreviation). They
  were fixed before any system was scored and split 21 dev / 21 test (`benchmarks/eval/queries.json`).
- Relevance labels (`qrels.json`) are graded 0/1/2 over the **whole corpus**, not only the
  retrieved results. Rule-based criteria per query (regex over conditions, interventions,
  MeSH, phase, countries, text) give a first grade. Then a blind second-pass review covers
  every top-10 result (pooled over all 8 systems) that the rules graded 0. The reviewer
  sees only the query and the trial's fields, not which system retrieved it.
- **The reviewer is Claude, an AI assistant, not a human domain expert.** All 80 overrides
  and their rationales are in `benchmarks/eval/overrides.json`. Independent human review is
  needed before these numbers are used outside this project.
- Protocol: all design choices (lexical weights, chunking, RRF k and weights, default
  model) were made on dev only. The test split was retrieved, its pool reviewed blind,
  and only then scored, once. Results below are that first scoring.
- Raw R@10 is tiny by construction: many queries have hundreds of relevant trials. The
  tables report capped recall, hits@10 / min(10, #relevant).
- Significance: paired randomization (sign-flip) test on per-query differences,
  20,000 rounds (`benchmarks/significance.py`).

Systems: `lexical_naive` = stock `websearch_to_tsquery` + `ts_rank` (AND semantics, no
IDF, no parsing); `lexical` = TrialGraph ranker (ADR 0002); `semantic_*` = pgvector HNSW
over chunk embeddings with max-over-chunks; `hybrid_*` = RRF of lexical and semantic
(ADR 0004).

### Dev split (21 queries) — 2026-12-25

| system | P@5 | P@10 | R@10 capped | MRR | nDCG@10 | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|
| lexical_naive | 0.838 | 0.748 | 0.805 | 0.952 | 0.779 | 0.5 | 1.7 |
| lexical | 0.952 | 0.890 | 0.948 | 1.000 | 0.904 | 7.4 | 28.7 |
| semantic_minilm | 0.914 | 0.838 | 0.876 | 0.976 | 0.797 | 13.2 | 16.3 |
| semantic_bge_small | 0.914 | 0.886 | 0.924 | 0.976 | 0.825 | 15.8 | 19.4 |
| semantic_pubmedbert | 0.876 | 0.843 | 0.871 | 0.898 | 0.752 | 19.0 | 25.2 |
| **hybrid_minilm (default)** | 0.962 | 0.924 | 0.981 | 1.000 | 0.938 | 11.9 | 32.1 |
| hybrid_bge_small | 0.952 | 0.909 | 0.967 | 1.000 | 0.911 | 12.4 | 32.6 |
| hybrid_pubmedbert | 0.924 | 0.890 | 0.948 | 1.000 | 0.889 | 14.9 | 34.5 |

### Held-out test split (21 queries) — 2026-12-25

| system | P@5 | P@10 | R@10 capped | MRR | nDCG@10 | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|
| lexical_naive | 0.809 | 0.776 | 0.837 | 0.952 | 0.836 | 0.6 | 1.5 |
| lexical | 0.933 | 0.914 | 0.975 | 0.976 | 0.925 | 5.0 | 34.3 |
| semantic_minilm | 0.848 | 0.857 | 0.887 | 0.952 | 0.780 | 13.0 | 17.7 |
| semantic_bge_small | 0.924 | 0.905 | 0.965 | 1.000 | 0.869 | 16.3 | 21.2 |
| semantic_pubmedbert | 0.829 | 0.829 | 0.848 | 0.905 | 0.728 | 18.4 | 28.8 |
| **hybrid_minilm (default)** | 0.943 | 0.924 | 0.984 | 1.000 | 0.897 | 10.6 | 37.1 |
| hybrid_bge_small | 0.952 | 0.929 | 1.000 | 1.000 | 0.904 | 10.7 | 37.3 |
| hybrid_pubmedbert | 0.943 | 0.900 | 0.960 | 1.000 | 0.868 | 13.2 | 41.6 |

Latency columns here are in-process (no HTTP), from the evaluation run itself.

### Significance (nDCG@10, b − a)

| split | comparison | mean diff | p | wins / losses / ties |
|---|---|---|---|---|
| dev | lexical − lexical_naive | +0.125 | 0.049 | 10 / 1 / 10 |
| test | lexical − lexical_naive | +0.089 | 0.009 | 8 / 0 / 13 |
| dev | semantic_bge_small − lexical | −0.079 | 0.041 | 3 / 12 / 6 |
| test | semantic_bge_small − lexical | −0.057 | 0.019 | 2 / 9 / 10 |
| dev | hybrid_minilm − lexical | +0.034 | 0.181 | 7 / 4 / 10 |
| test | hybrid_minilm − lexical | −0.028 | 0.054 | 2 / 8 / 11 |
| dev | hybrid_bge_small − lexical | +0.007 | 0.688 | 6 / 6 / 9 |
| test | hybrid_bge_small − lexical | −0.021 | 0.288 | 3 / 5 / 13 |

### What this supports, and what it does not

- The TrialGraph lexical ranker is better than stock PostgreSQL FTS on both splits
  (p < 0.05). This is the most robust result.
- Semantic-only retrieval is worse than lexical on both splits. Embeddings alone are not
  a good default for this kind of search.
- Hybrid and lexical cannot be told apart with 21 queries per split. Hybrid was ahead on
  dev and slightly behind on test, where it lost on precise entity queries
  ("HER2-low breast cancer", "Experimental treatments targeting BRCA1 or BRCA2",
  "KRAS G12D"). The natural-language category is the weakest for every system
  (test nDCG@10 0.46–0.54).
- P@10 ≥ 0.80 holds for lexical, semantic_bge_small and all hybrid systems on both splits,
  **for this corpus, these queries and these AI-reviewed labels**. That is not yet evidence
  for the roadmap's P@10 target: the corpus is 10× smaller than the target, 21 queries is
  few, and the labels are not expert-reviewed.
- The test split has now been used. Further retrieval changes need a new held-out set.

### Per-category nDCG@10 (test)

| category (n) | lexical | semantic_bge_small | hybrid_minilm | hybrid_bge_small |
|---|---|---|---|---|
| ambiguous_abbreviation (3) | 1.000 | 0.968 | 1.000 | 1.000 |
| disease (2) | 1.000 | 0.945 | 0.979 | 1.000 |
| exact_drug (3) | 0.960 | 0.949 | 0.949 | 0.994 |
| exact_gene (2) | 0.979 | 0.825 | 0.871 | 0.924 |
| geographic (1) | 1.000 | 1.000 | 1.000 | 1.000 |
| multi_entity (1) | 1.000 | 0.849 | 0.954 | 0.913 |
| natural_language (3) | 0.533 | 0.478 | 0.540 | 0.464 |
| phase_constraint (2) | 1.000 | 1.000 | 1.000 | 1.000 |
| rare_term (2) | 1.000 | 0.889 | 0.927 | 0.954 |
| synonym (2) | 1.000 | 0.945 | 0.932 | 0.972 |

## 1b. Entity-aware ranking (M7) — 2026-12-25

Design and decision: docs/adr/0007-entity-aware-ranking.md.

### Method

- **New query set** `benchmarks/eval/v2/queries.json`, 30 queries (8 dev, 22 test), in five
  categories:
  - brand or code names;
  - drug classes and targets;
  - lay terms;
  - non-drug controls, where an entity signal could pull in drug trials;
  - one multi-entity query.
  Criteria were committed before any system ran on these queries. Drug-class lists come
  from public pharmacology knowledge, not from the Open Targets or ChEMBL data the system
  links to.
- **Labels and review**: same field semantics, grading and blind pool review as section 1.
  27 overrides in `eval/v2/overrides.json`: 4 from the dev pool, reviewed before tuning,
  and 23 from the 148 pooled test results, committed before scoring. The reviewer is again
  Claude, not a domain expert.
- **Tuning**: the entity signal was designed on the dev splits of both sets. The weight
  sweep (0.5–3) moved nDCG@10 by at most 0.04, so weight 1 was kept. Test was scored once,
  after the code and the labels were committed.
- **Systems**: `+ent` = the mode plus the entity list (direct links and graph expansion);
  `+ent_direct` = direct links only.

### v2 held-out test (22 queries)

| system | P@5 | P@10 | R@10 capped | MRR | nDCG@10 |
|---|---|---|---|---|---|
| lexical | 0.791 | 0.732 | 0.736 | 0.932 | 0.661 |
| lexical+ent_direct | 0.827 | 0.764 | 0.823 | 0.947 | 0.755 |
| lexical+ent | 0.855 | 0.791 | 0.850 | 0.955 | 0.791 |
| hybrid_minilm | 0.818 | 0.718 | 0.741 | 0.966 | 0.668 |
| **hybrid_minilm+ent (API default)** | 0.873 | 0.809 | 0.868 | 1.000 | 0.803 |
| hybrid_bge_small | 0.809 | 0.741 | 0.746 | 0.932 | 0.677 |
| hybrid_bge_small+ent | 0.873 | 0.800 | 0.859 | 0.977 | 0.805 |

Significance (paired randomization, 20,000 rounds):

| comparison | metric | mean diff | p | wins / losses / ties |
|---|---|---|---|---|
| lexical+ent − lexical | nDCG@10 | +0.130 | 0.007 | 11 / 2 / 9 |
| lexical+ent − lexical | P@10 | +0.059 | 0.109 | 6 / 1 / 15 |
| hybrid_minilm+ent − hybrid_minilm | nDCG@10 | +0.134 | < 0.001 | 13 / 3 / 6 |
| hybrid_minilm+ent − hybrid_minilm | P@10 | +0.091 | 0.008 | 11 / 1 / 10 |
| hybrid_bge_small+ent − hybrid_bge_small | nDCG@10 | +0.128 | 0.002 | 14 / 2 / 6 |
| hybrid_bge_small+ent − hybrid_bge_small | P@10 | +0.059 | 0.052 | 8 / 1 / 13 |
| lexical+ent − lexical+ent_direct (graph expansion) | nDCG@10 | +0.036 | 0.061 | 5 / 0 / 17 |

Per category (nDCG@10, test):

| category (n) | lexical | lexical+ent | hybrid_minilm | hybrid_minilm+ent | hybrid_bge_small | hybrid_bge_small+ent |
|---|---|---|---|---|---|---|
| brand_name (6) | 0.586 | 0.951 | 0.578 | 0.907 | 0.584 | 0.901 |
| lay_term (4) | 0.783 | 0.826 | 0.814 | 0.859 | 0.897 | 0.921 |
| multi_entity (1) | 0.817 | 0.862 | 0.800 | 0.798 | 0.700 | 0.744 |
| non_drug_control (3) | 0.848 | 0.848 | 0.802 | 0.825 | 0.820 | 0.844 |
| target_class (8) | 0.566 | 0.623 | 0.597 | 0.689 | 0.580 | 0.668 |

### v2 dev (8 queries, used for design)

| system | P@5 | P@10 | R@10 capped | MRR | nDCG@10 |
|---|---|---|---|---|---|
| lexical | 0.925 | 0.875 | 0.875 | 0.938 | 0.838 |
| lexical+ent | 0.950 | 0.912 | 0.912 | 1.000 | 0.886 |
| hybrid_minilm | 0.925 | 0.863 | 0.863 | 1.000 | 0.824 |
| hybrid_minilm+ent | 0.975 | 0.925 | 0.925 | 1.000 | 0.884 |
| hybrid_bge_small | 0.900 | 0.887 | 0.887 | 0.938 | 0.839 |
| hybrid_bge_small+ent | 0.975 | 0.925 | 0.925 | 1.000 | 0.896 |

### Original queries (section 1), as a no-regression check

The v1 test split was already scored once in M5, so these are not held-out results. The
entity systems added 2 new pooled test results, both reviewed and graded 0.

| system | v1 dev nDCG@10 | v1 test P@10 | v1 test nDCG@10 |
|---|---|---|---|
| lexical | 0.904 | 0.914 | 0.925 |
| lexical+ent | 0.911 | 0.919 | 0.918 |
| hybrid_minilm | 0.938 | 0.924 | 0.897 |
| hybrid_minilm+ent | 0.930 | 0.914 | 0.893 |
| hybrid_bge_small | 0.911 | 0.929 | 0.904 |
| hybrid_bge_small+ent | 0.917 | 0.919 | 0.896 |

v1 test nDCG@10 differences: −0.008 (p = 0.50), −0.004 (p = 0.69), −0.008 (p = 0.44).

### What this supports, and what it does not

- **Supported**: on queries whose words the registry text often lacks (brand names, drug
  classes, lay terms), the entity signal significantly improves nDCG@10 in every mode, by
  about +0.13.
- **Brand names gain the most.** For example, "Leqembi" goes from 0.000 to 1.000
  (lexical): the registry says lecanemab, and the trade name is a ChEMBL alias.
- **Drug classes gain less.** Classes without a recognizable gene alias ("anti-amyloid
  monoclonal antibody") are not recognized at all.
- **Losses**: "SGLT2 inhibitor heart failure" (lexical 0.489 → 0.366) and "EGFR tyrosine
  kinase inhibitor lung cancer" (0.685 → 0.673).
- **No measurable effect on the general M5 query set**, in either direction.
- **v2 is not a random sample of user queries.** It over-represents the query types the
  feature targets, so the +0.13 does not transfer to all traffic.
- **Graph expansion** (drug targets a recognized gene) helped on 5 queries and hurt none,
  but with p = 0.061 its contribution is not established.

## 1c. Retrieval quality at full scale (M9) — 2026-12-25

### Method

Same queries, criteria and review protocol as sections 1 and 1b, on 188,028 trials, all
splits together (v1: 42 queries, v2: 30). Every system was run once without printing
metrics (`run_eval.py --quiet`). Their pooled top-10 results that the rules grade 0 were
reviewed blind: 310 for the four baseline systems, then 15 more surfaced only by the entity
systems (`benchmarks/eval/*overrides.json`, entries with a `round`). Labels were then
rebuilt and every system scored once. BGE-small and PubMedBERT were not embedded at full
scale, so only MiniLM systems appear. Labels: `qrels-full.json` (git-ignored, rebuilt with
`build_qrels.py --qrels qrels-full.json`).

### v1 (42 queries)

| system | P@5 | P@10 | MRR | nDCG@10 |
|---|---|---|---|---|
| lexical_naive | 0.910 | 0.891 | 0.937 | 0.841 |
| lexical | 0.967 | 0.952 | 0.960 | 0.909 |
| semantic_minilm | 0.881 | 0.881 | 0.944 | 0.782 |
| hybrid_minilm | 0.957 | 0.957 | 0.964 | 0.909 |
| lexical+ent | 0.962 | 0.957 | 0.960 | 0.902 |
| lexical+ent_direct | 0.962 | 0.957 | 0.960 | 0.902 |
| **hybrid_minilm+ent (API default)** | 0.971 | 0.969 | 0.976 | 0.910 |

### v2 (30 queries)

| system | P@5 | P@10 | MRR | nDCG@10 |
|---|---|---|---|---|
| lexical_naive | 0.913 | 0.913 | 0.940 | 0.837 |
| lexical | 0.933 | 0.907 | 0.956 | 0.830 |
| semantic_minilm | 0.747 | 0.737 | 0.817 | 0.620 |
| hybrid_minilm | 0.880 | 0.863 | 0.892 | 0.779 |
| lexical+ent | 0.960 | 0.950 | 0.972 | 0.892 |
| lexical+ent_direct | 0.960 | 0.950 | 0.972 | 0.873 |
| **hybrid_minilm+ent (API default)** | 0.980 | 0.967 | 0.983 | 0.898 |

Capped R@10 equals P@10 here: every query has at least 10 relevant trials at this scale.

Significance (paired randomization, 20,000 rounds, all queries of the set):

| set | comparison | metric | mean diff | p | wins / losses / ties |
|---|---|---|---|---|---|
| v1 | lexical − lexical_naive | nDCG@10 | +0.068 | 0.003 | 15 / 2 / 25 |
| v1 | semantic_minilm − lexical | nDCG@10 | −0.128 | 0.009 | 5 / 26 / 11 |
| v1 | hybrid_minilm − lexical | nDCG@10 | −0.000 | 0.99 | 5 / 6 / 31 |
| v1 | hybrid_minilm+ent − hybrid_minilm | nDCG@10 | +0.000 | 0.97 | 3 / 3 / 36 |
| v1 | lexical+ent − lexical | nDCG@10 | −0.008 | 0.44 | 2 / 3 / 37 |
| v2 | lexical+ent − lexical | nDCG@10 | +0.062 | 0.001 | 12 / 1 / 17 |
| v2 | hybrid_minilm+ent − hybrid_minilm | nDCG@10 | +0.119 | 0.003 | 13 / 2 / 15 |
| v2 | hybrid_minilm+ent − hybrid_minilm | P@10 | +0.103 | 0.016 | 7 / 0 / 23 |
| v2 | lexical+ent − lexical+ent_direct (graph expansion) | nDCG@10 | +0.019 | 0.13 | 4 / 0 / 26 |
| v2 | semantic_minilm − lexical | nDCG@10 | −0.211 | 0.005 | 7 / 21 / 2 |
| v2 | lexical − lexical_naive | nDCG@10 | −0.007 | 0.81 | 7 / 9 / 14 |

Per category (nDCG@10):

| set | category (n) | lexical | hybrid_minilm | lexical+ent | hybrid_minilm+ent |
|---|---|---|---|---|---|
| v1 | ambiguous_abbreviation (5) | 0.671 | 0.765 | 0.671 | 0.783 |
| v1 | natural_language (6) | 0.665 | 0.710 | 0.600 | 0.604 |
| v1 | other 8 categories (31) | 0.97–1.00 | 0.89–1.00 | 0.97–1.00 | 0.95–1.00 |
| v2 | brand_name (8) | 0.884 | 0.557 | 1.000 | 0.960 |
| v2 | lay_term (6) | 0.702 | 0.886 | 0.765 | 0.875 |
| v2 | multi_entity (1) | 0.880 | 0.727 | 0.951 | 0.727 |
| v2 | non_drug_control (4) | 0.965 | 0.915 | 0.965 | 0.915 |
| v2 | target_class (11) | 0.807 | 0.837 | 0.851 | 0.874 |

### What this supports, and what it does not

- **P@10 ≥ 0.80** holds at 188k trials for every system except semantic-only on v2, and
  the API default reaches 0.97 on both sets. Read this as "the top 10 are rarely
  off-topic", not as ranking quality, for four reasons:
  1. With 40× more trials, most queries have hundreds or thousands of relevant trials
     (e.g. "Alternative drugs targeting the same biological pathway as pembrolizumab":
     7,149). Filling ten slots with relevant trials is easier than on the dev corpus.
  2. Review only upgrades rule-0 results. A trial the rules grade relevant is never
     re-checked, so rule false positives inflate every system equally.
  3. The reviewer is Claude, an AI, not a domain expert; 72 queries is a small set.
  4. Both test splits were scored before (M5, M7), so these are not held-out numbers.
- **Robust across scales:** semantic-only is worse than lexical (both sets, p < 0.01), and
  the entity signal helps the v2 query types (+0.06 to +0.12 nDCG@10, p ≤ 0.003) without
  measurable effect on v1.
- **Changed at scale:** the TrialGraph lexical ranker no longer beats stock FTS on v2
  (p = 0.81); with this many matching trials, both fill the top 10 with relevant ones.
  It still does on v1 (+0.068, p = 0.003).
- **New failure: "AD" scores 0 for every system.** One sponsor's product codes
  ("AD-221", "AD-2101", …) tokenize to the word "ad" and outrank both Alzheimer disease
  and atopic dermatitis trials. "RA" is weak for lexical (0.35) for similar reasons. The
  query is in the already-used test split, so no fix was tuned on it; a fix needs a new
  held-out set of abbreviation queries (M10).
- Natural-language queries remain the weakest category (nDCG@10 0.60–0.71).

### Re-run after gene-synonym validation (enrichment run 14) — 2026-12-26

Same command, labels and systems; metrics hidden until the pool was checked.
- Every system returned the same top 10, in the same order, for all 72 queries.
- So the pooled pairs were identical to M9 and needed no review. The rebuilt
  `qrels-full.json` files are byte-identical to M9's.
- Every metric in the two tables above is unchanged.
- The query sets do not exercise the change. The gene-named queries (HER2, KRAS, BRCA1,
  EGFR, CD38, IL-6, PD-1, GLP-1) use mappings that survived validation, and no query names a
  dropped synonym. This shows no regression; the recall cost is measured in
  docs/ENTITY_LINK_AUDIT.md (audit 4) instead.
- The result files were not re-committed: apart from per-query timings, which were taken
  without warm-up right after the enrichment and graph rebuild, they match
  `eval-full-v1.json` and `eval-full-v2.json`.

## 2. API latency (end to end, HTTP)

`benchmarks/run_latency.py`, 35 queries (`benchmarks/queries/latency.txt`) × 5 repeats,
`page_size=20`, facets on, 2026-12-25. "Cold" = the first time each query is sent to this
process: query embedding not cached, PostgreSQL buffers already warm. "Warm" = repeats 2–5.
Server-side time is from the `Server-Timing` header.

| concurrency | mode | cold p50 / p95 / p99 ms | warm p50 / p95 / p99 ms | warm server p95 ms |
|---|---|---|---|---|
| 1 | lexical | 13.0 / 37.9 / 39.6 | 13.0 / 37.6 / 39.7 | 35.6 |
| 1 | semantic | 18.9 / 21.7 / 29.7 | 12.1 / 14.7 / 16.1 | 13.0 |
| 1 | hybrid | 18.6 / 39.8 / 44.4 | 18.4 / 43.1 / 46.0 | 41.2 |
| 4 | lexical | 24.9 / 73.0 / 75.2 | 22.3 / 101.8 / 140.0 | 97.2 |
| 4 | semantic | 22.9 / 27.3 / 28.0 | 22.7 / 104.0 / 106.6 | 98.6 |
| 4 | hybrid | 29.8 / 58.6 / 61.1 | 30.1 / 103.3 / 144.7 | 100.8 |

- **Process cold start:** the first semantic or hybrid request after API start took
  6.1 s (model load from the local cache). It was excluded from the table above.
  Production should load the model at startup (planned for M9).
- Lexical p95 is driven by broad queries whose candidate sets are large. ADR 0002 has the
  EXPLAIN ANALYZE: a sequential scan over 1,326 candidates, 24 ms. A two-stage ranking
  mitigation is planned for M9, where it will matter at 10× the corpus size.
- At concurrency 4 a single worker serialises the CPU-bound encoder and ranking. p95 rises
  to around 100 ms, still far below 500 ms, but at 4,653 trials.

### Full corpus (M9) — 2026-12-25

Same script and 35 queries, 188,028 trials, machine otherwise idle, API started with the
model preload (M9). Server-side p95 is 2–7 ms below the client p95 in every row (HTTP and queueing overhead).

| concurrency | mode | entities | cold p50 / p95 / p99 ms | warm p50 / p95 / p99 ms |
|---|---|---|---|---|
| 1 | lexical | off | 125.2 / 219.6 / 304.7 | 115.7 / 233.0 / 254.2 |
| 1 | semantic | off | 88.5 / 170.1 / 174.0 | 19.1 / 28.3 / 52.9 |
| 1 | hybrid | off | 141.2 / 246.7 / 298.3 | 147.3 / 262.4 / 287.9 |
| 1 | lexical | on | – | 131.6 / 256.5 / 315.2 |
| 1 | **hybrid (API default)** | on | – | 163.4 / 292.1 / 312.8 |
| 4 | lexical | off | 158.6 / 308.6 / 426.4 | 161.5 / 326.2 / 538.7 |
| 4 | semantic | off | 62.4 / 143.4 / 165.0 | 31.0 / 60.9 / 106.5 |
| 4 | hybrid | off | 192.7 / 418.2 / 453.7 | 194.6 / 448.3 / 474.7 |
| 4 | lexical | on | – | 183.7 / 385.9 / 484.6 |
| 4 | **hybrid (API default)** | on | – | 213.8 / 437.5 / 464.6 |

"Cold" is the first time this API process sees each query (query embedding not cached);
the "on" passes reuse the embeddings cached by the "off" passes, so only their warm columns
are reported. 0 errors in all runs. Raw: `latency-full-c1.json`, `latency-full-c4.json`,
`latency-full-entities-c{1,4}.json`.

**Database restarted just before the run** (shared buffers empty; the OS file cache was not
flushed, which needs root), 3 repeats, concurrency 1, hybrid first
(`latency-full-pgcold-c1.json`):

| mode (order run) | first pass p50 / p95 / max ms | passes 2–3 p50 / p95 / max ms |
|---|---|---|
| hybrid (1st) | 225.0 / 394.7 / 596.9 | 198.7 / 335.1 / 354.8 |
| lexical (2nd) | 121.6 / 212.0 / 285.1 | 116.2 / 217.2 / 305.9 |
| semantic (3rd) | 68.0 / 115.3 / 301.5 | 20.0 / 30.5 / 52.1 |

Other cold costs:
- **First request after API start**: hybrid 0.53 s with the model preloaded at startup
  (6.1 s in M5, when the first request loaded the model).
- **`/statistics`**: 5.1 s to compute over 188k trials and 2.1M locations; 2 ms while
  cached. The cache is dropped when PostgreSQL's per-table write counters change, so the
  first request after an ingestion or enrichment run pays the 5 s again.

**Against the roadmap target (P95 < 500 ms):** met for every mode at concurrency 1 and 4
on this machine, for these 35 queries. The margin at concurrency 4 is small (hybrid p95
448 ms, lexical p99 539 ms) with one API worker; lexical ranking cost (section 5) is
what to reduce first.

## 2b. Knowledge-graph and entity endpoints — 2026-12-25

`benchmarks/run_graph_latency.py`:
- workload: 30 seeded-random nodes of each type (disease, drug, target, trial) for
  neighbours and subgraph, plus 30 random pairs each of drug → disease, target → disease
  and trial → trial for paths, plus 30 random aliases for entity search;
- hubs are included; 3 passes (1 cold + 2 warm), concurrency 1, default parameters;
- graph build 1: 15,164 nodes, 75,806 edges.

| endpoint | warm p50 ms | warm p95 ms | warm p99 ms | warm max ms | outcome (first pass) |
|---|---|---|---|---|---|
| `/graph/neighbors` (limit 50) | 2.3 | 4.1 | 6.6 | 7.1 | – |
| `/graph/subgraph` (depth 2, 150 nodes, 25 per node) | 6.8 | 34.4 | 108.5 | 117.6 | node budget hit 38/120, fan-out cap hit 97/120 |
| `/graph/path` drug → disease (depth ≤ 4) | 5.6 | 27.5 | 111.2 | 111.2 | found 22, none within depth 8; all exhaustive |
| `/graph/path` target → disease | 4.6 | 24.7 | 98.5 | 98.5 | found 23, none within depth 7; all exhaustive |
| `/graph/path` trial → trial | 6.9 | 11.0 | 11.7 | 11.7 | found 28, none within depth 2; all exhaustive |
| `/entities?q=` | 9.0 | 12.8 | 14.5 | 14.5 | – |

`graph build` itself takes 1.3 s (one transaction, INSERT … SELECT).

Search with and without the entity signal (`run_latency.py --entities both`, 35 queries ×
5 repeats, HTTP, concurrency 1):

| mode | entities | warm p50 ms | warm p95 ms | warm p99 ms |
|---|---|---|---|---|
| lexical | off | 13.6 | 37.2 | 39.8 |
| lexical | on | 14.8 | 38.9 | 40.2 |
| hybrid | off | 19.2 | 42.2 | 44.5 |
| hybrid | on | 20.9 | 44.3 | 45.3 |

The "on" passes ran after the "off" passes, so their cold numbers (in the JSON) reuse cached
query embeddings and are not comparable. Use the warm columns.

**Re-measured after the M8 fan-out change** (relationship types interleaved, one extra
window function), same workload and seed (`latency-graph-m8-c1.json`):

| endpoint | warm p50 ms | warm p95 ms | warm p99 ms | warm max ms |
|---|---|---|---|---|
| `/graph/neighbors` | 2.4 | 4.3 | 7.2 | 22.8 |
| `/graph/subgraph` | 7.4 | 36.9 | 44.1 | 47.8 |
| `/graph/path` drug → disease | 7.0 | 32.3 | 53.8 | 53.8 |
| `/graph/path` target → disease | 5.4 | 35.9 | 48.7 | 48.7 |
| `/graph/path` trial → trial | 8.2 | 12.5 | 29.6 | 29.6 |
| `/entities?q=` | 9.2 | 13.0 | 14.7 | 14.7 |

Path outcomes were identical to the M7 run (same paths found, all exhaustive). The p95
values moved by +2 to +11 ms; with 60 warm samples per row, this single run cannot separate
the change from run-to-run variation. `/statistics` (the analytics page) takes 87 ms warm
(6 sequential calls, 86–88 ms); it is uncached.

### Graph endpoints at full scale (M9) — 2026-12-25

Same workload and seed, graph build 2: 421,227 nodes (188,028 trials, 218,513
publications, 7,431 drugs, 4,842 diseases, 2,413 targets), 1,417,389 edges
(110,190 inferred). `latency-graph-full-c1.json`.

| endpoint | warm p50 ms | warm p95 ms | warm p99 ms | warm max ms | outcome (first pass) |
|---|---|---|---|---|---|
| `/graph/neighbors` | 2.9 | 9.8 | 16.7 | 48.9 | – |
| `/graph/subgraph` | 14.3 | 82.8 | 121.8 | 124.8 | node budget hit 48/120, fan-out cap hit 101/120 |
| `/graph/path` drug → disease | 20.4 | 302.0 | 342.3 | 342.3 | found 24; 5 pairs with no path within the depth limit; 1 pair disconnected |
| `/graph/path` target → disease | 17.1 | 283.7 | 316.8 | 316.8 | found 27; 3 pairs with no path within the depth limit |
| `/graph/path` trial → trial | 26.4 | 150.8 | 173.1 | 173.1 | found 20; 10 pairs with no path within the depth limit |
| `/entities?q=` | 26.9 | 45.5 | 56.0 | 56.0 | – |

Path search has the slowest tail at scale (p95 ≈ 300 ms, ≈ 27 ms on the dev graph): the
bidirectional search expands hub nodes with thousands of neighbours before the depth limit
stops it. All endpoints stay under 500 ms.

## 2c. Frontend bundle (M8, `npm run build`)

| chunk | size | gzip |
|---|---|---|
| main (search, trial detail, layout) | 330 kB | 103 kB |
| graph explorer (Cytoscape.js), loaded on demand | 466 kB | 147 kB |
| analytics (Recharts), loaded on demand | 425 kB | 120 kB |
| CSS | 26 kB | 6 kB |

## 3. Indexes and storage (dev corpus)

| object | size |
|---|---|
| `trials` heap | 8.1 MB |
| `ix_trials_search_vector` (GIN) | 7.7 MB |
| `trial_embeddings` (3 models × 9,869 chunks) | 156 MB total incl. indexes |
| HNSW MiniLM / BGE-small (384-d) | 19 MB each |
| HNSW PubMedBERT (768-d) | 39 MB |

### Full corpus (M9, 188,028 trials, before the entity rebuild)

| object | size |
|---|---|
| database | 7.0 GB |
| `trial_embeddings` (MiniLM 385,638 chunks; BGE-small and PubMedBERT still cover only the 9,869 dev chunks) | 1.67 GB incl. indexes |
| HNSW MiniLM (384-d, m=16, ef_construction=64) | 750 MB |
| `trial_source_records` (raw registry JSON, mostly TOAST) | 1.45 GB |
| `trials` incl. indexes | 1.27 GB |
| `ix_trials_search_vector` (GIN) | 112 MB |
| `trial_outcomes` / `trial_mesh_terms` / `trial_locations` | 529 / 483 / 359 MB |
| `publications` (218,513 records) | 494 MB |

## 4. Ingestion and embedding throughput

| job | result |
|---|---|
| `ingest dev` first run | 5,100 records received → 4,653 trials inserted, 447 cross-query duplicates, 0 rejected; 139.4 s, including one failure and resume (see DEVELOPMENT.md) |
| `ingest dev` re-run (idempotency) | 0 inserted, 0 updated, 5,100 unchanged; 83.5 s (61 records/s; 15 pages of up to 1,000 full study records each, not yet profiled) |
| embed MiniLM (MPS) | 9,869 chunks in 23.6 s (418 chunks/s); HNSW build 1.7 s |
| embed BGE-small (MPS) | 61.8 s (160 chunks/s); HNSW build 1.9 s |
| embed PubMedBERT (MPS) | 159.4 s (62 chunks/s); HNSW build 3.0 s |
| embed re-run (no text changes) | 0 chunks re-encoded |

### Full corpus (M9, 2026-12-25)

| job | result |
|---|---|
| `ingest full` | 185,786 records (the whole `full` profile) → 183,375 inserted, 2,411 unchanged (already in the dev corpus), 0 rejected; 583 s (319 records/s), 187 HTTP requests, 0 retries; peak RSS 0.98 GB. Corpus: 188,028 trials |
| `index refresh-stats` | 596,659 lexemes in 6.7 s |
| `enrich publications` | 211,358 PMIDs requested over two runs. Run 1 stopped after 78k on an HTTP 400 that did not recur when the same batch was re-sent; run 2 resumed from the stored set: 133,162 fetched in 1,129 s. 218,513 publications stored; 216 PMIDs not returned by NCBI |
| embed MiniLM (MPS), `--rebuild-index` | 375,769 new chunks (385,638 total) in 836 s: 749 s encoding (502 chunks/s), the rest database writes; HNSW build over 385,638 vectors 105 s; index 750 MB |
| embed re-run, nothing to do | 17 s (reads and hashes every trial's chunks) |
| `enrich entities` (Open Targets 26.09) | 5,824 s, 11,184 GraphQL requests at the client's 2 req/s limit. Queried 264,540 drug, 61,605 target and 21,814 disease terms; 506,642 trial–entity links; 188,258 relations kept (692,081 text-mining-only or trial-only associations dropped). Most of the time is target–disease associations, fetched per target |
| `graph build` | 35.0 s: 421,227 nodes, 1,417,389 edges (dev corpus: 1.3 s) |
| `enrich entities`, run 14 (gene-synonym validation, 2026-12-26) | 4,034 s, 7,704 GraphQL requests (fewer than run 13 because resolutions are cached per release). 505,238 trial–entity links (18,522 gene mentions; 1,405 unconfirmed synonym mentions dropped); 173,020 relations kept (692,198 dropped); 1,534 unlinked targets pruned |
| `graph build` after run 14 | 70.1 s wall, 67.0 s in the build: 420,958 nodes, 1,400,747 edges. Twice build 2's time; it ran right after enrichment, and the cause was not investigated |

Index maintenance for bulk loads, one run each (PubMed enrichment was running alongside):

| approach | non-encoding cost per chunk | projected for 375,769 chunks |
|---|---|---|
| drop index, insert, rebuild once (`--rebuild-index`) | 0.19 ms + 105 s build | ~175 s |
| insert into the live index (9,881 chunks re-embedded) | 1.14 ms | ~430 s, a lower bound (inserts get slower as the graph grows) |

The rebuild is faster for bulk loads; for small updates the live index is (11 s for 9,881
chunks against a 105 s rebuild), so `--rebuild-index` is opt-in.

## 5. Query planning and profiling at full scale (M9) — 2026-12-25

`EXPLAIN (ANALYZE, BUFFERS)` of the lexical candidate-and-rank query and its count query,
warm cache, machine idle, `SET LOCAL random_page_cost` per transaction:

| query | candidates | `random_page_cost = 4` (default) | `= 1.1` (migration 0008) |
|---|---:|---|---|
| "cancer", rank top 200 | 40,674 | parallel **seq scan**, 223 ms | parallel bitmap (GIN), 91 ms |
| "cancer", count | 40,674 | **seq scan**, 347 ms | bitmap (GIN), 26 ms |
| "pain after surgery", rank top 200 | 33,607 | parallel **seq scan**, 247 ms | parallel bitmap, 100 ms |
| "breast cancer", rank top 200 | 8,389 | bitmap, 66 ms | bitmap, 66 ms |

With the default cost model, PostgreSQL estimates a random page read at 4× a sequential
one and picks a sequential scan for broad terms (here, terms matching 18–22% of trials). That scan
reads every row's `search_vector` from TOAST, which costs far more than the estimate. On
SSD storage random reads cost about as much as sequential ones, so migration 0008 sets
`random_page_cost = 1.1` for the database. Selective queries are unaffected. In-process
lexical p95 over the latency queries fell from about 445 ms to about 227 ms (measured during
the PubMed run, so with background load).

What remains:
- **Lexical ranking** is `ts_rank` on every candidate: 65 ms for 8k candidates, about
  90 ms for 40k with three parallel workers, more under concurrency. A two-stage ranker
  (cheap first pass, exact rank on the top few thousand) was considered for M9 but not
  built: p95 is within the target, and changing the ranking needs a fresh held-out query
  set to evaluate (M10).
- **Semantic search** (HNSW, `ef_search` 100, iterative scan for filtered queries) stays
  fast: warm p99 53 ms. The slowest case is a filtered query whose filter keeps few trials
  ("Recruiting Alzheimer's disease trials in California"), where the iterative scan visits
  more of the graph.
- **Caches** evaluated: the query-embedding LRU (semantic cold p50 88 ms → warm 19 ms),
  the `/statistics` cache (5.1 s → 2 ms) and PostgreSQL's buffers (hybrid first pass after
  a restart: p95 395 ms against 262 ms warm). The 7 GB database does not fit the 1 GB
  `shared_buffers`; the OS file cache holds the rest on this 18 GB machine.

## Reproduce

```bash
cd backend
export HF_HOME=../.local/hf
uv run python ../benchmarks/build_qrels.py
uv run python ../benchmarks/run_eval.py --systems all --split dev --warmup
uv run python ../benchmarks/tune_fusion.py --model minilm      # dev only
python3 ../benchmarks/significance.py --split dev --a lexical --b hybrid_minilm
uv run uvicorn app.main:app --port 8000 &
uv run python ../benchmarks/run_latency.py --modes lexical,semantic,hybrid --concurrency 1
# M7
uv run trialgraph graph build
uv run python ../benchmarks/build_qrels.py --set v2
uv run python ../benchmarks/run_eval.py --set v2 --split test --warmup \
  --systems lexical,lexical+ent,lexical+ent_direct,hybrid_minilm,hybrid_minilm+ent,hybrid_bge_small,hybrid_bge_small+ent
uv run python ../benchmarks/significance.py --results ../benchmarks/results/eval-v2-test.json \
  --a hybrid_minilm --b hybrid_minilm+ent
uv run python ../benchmarks/run_latency.py --modes lexical,hybrid --entities both
uv run python ../benchmarks/run_graph_latency.py --out ../benchmarks/results/latency-graph-c1.json
# M9 (full corpus; hours of network time, see section 4)
uv run trialgraph ingest full && uv run trialgraph index refresh-stats
uv run trialgraph enrich publications && uv run trialgraph embed --model minilm --rebuild-index
uv run trialgraph enrich entities && uv run trialgraph graph build
for s in v1 v2; do
  uv run python ../benchmarks/build_qrels.py --set $s --qrels qrels-full.json
  uv run python ../benchmarks/run_eval.py --set $s --split all --qrels qrels-full.json \
    --systems lexical_naive,lexical,semantic_minilm,hybrid_minilm,lexical+ent,lexical+ent_direct,hybrid_minilm+ent \
    --out ../benchmarks/results/eval-full-$s.json
done
uv run python ../benchmarks/run_latency.py --modes lexical,semantic,hybrid --concurrency 4
```
