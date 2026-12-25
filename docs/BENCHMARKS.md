# Benchmarks

Every number here was measured on the date shown and is reproducible from the scripts in
`benchmarks/`. The raw JSON, with run metadata, is in `benchmarks/results/`. Nothing here is
extrapolated to larger corpora.

**Scope warning.** All results below use the *development* corpus: 4,653 ClinicalTrials.gov
studies from 15 topic queries (`ingest dev`). The 50k-trial targets in the roadmap have
not been measured yet (M9).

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

## 3. Indexes and storage (dev corpus)

| object | size |
|---|---|
| `trials` heap | 8.1 MB |
| `ix_trials_search_vector` (GIN) | 7.7 MB |
| `trial_embeddings` (3 models × 9,869 chunks) | 156 MB total incl. indexes |
| HNSW MiniLM / BGE-small (384-d) | 19 MB each |
| HNSW PubMedBERT (768-d) | 39 MB |

## 4. Ingestion and embedding throughput

| job | result |
|---|---|
| `ingest dev` first run | 5,100 records received → 4,653 trials inserted, 447 cross-query duplicates, 0 rejected; 139.4 s, including one failure and resume (see DEVELOPMENT.md) |
| `ingest dev` re-run (idempotency) | 0 inserted, 0 updated, 5,100 unchanged; 83.5 s (61 records/s; 15 pages of up to 1,000 full study records each, not yet profiled) |
| embed MiniLM (MPS) | 9,869 chunks in 23.6 s (418 chunks/s); HNSW build 1.7 s |
| embed BGE-small (MPS) | 61.8 s (160 chunks/s); HNSW build 1.9 s |
| embed PubMedBERT (MPS) | 159.4 s (62 chunks/s); HNSW build 3.0 s |
| embed re-run (no text changes) | 0 chunks re-encoded |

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
```
