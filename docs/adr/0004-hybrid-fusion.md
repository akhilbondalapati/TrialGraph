# ADR 0004 — Hybrid retrieval with Reciprocal Rank Fusion (k = 60, equal weights)

Status: accepted (2026-12-25) · Revisit when entity-aware boosts land (M6)

## Context

Lexical scores (IDF-weighted `ts_rank`) and cosine similarities are on unrelated scales and
their distributions shift per query, so score interpolation would need per-query
normalisation that is fragile with few candidates. Rank-based fusion avoids that.

## Decision

- Each retriever returns up to 200 candidates under the same SQL filters (filters are
  applied inside both retrievers, so hybrid results never violate a filter).
- Fused score = Σ_r w_r / (k + rank_r) with k = 60 and w_lexical = w_semantic = 1.0.
  Ties break on lexical rank, then NCT id, so results are deterministic.
- Semantic document score = maximum cosine similarity over a trial's chunks
  (head chunk + up to 3 description windows).
- Every hybrid result carries an explanation: lexical rank and score, semantic rank and
  similarity, which chunk matched, matched terms and fields, and signals such as
  "found by both lexical and semantic retrieval".

## Evidence (dev split only; `benchmarks/tune_fusion.py`, MiniLM)

| setting | P@10 | nDCG@10 |
|---|---|---|
| RRF k=60, semantic weight 1.0 (chosen) | 0.924 | 0.938 |
| RRF k=100, semantic weight 1.0 | 0.924 | 0.936 |
| RRF k=30, semantic weight 1.0 | 0.914 | 0.932 |
| RRF k=10, semantic weight 0.5 | 0.910 | 0.922 |
| RRF k=60, semantic weight 1.5 | 0.905 | 0.903 |
| semantic alone, max over chunks (chosen) | 0.838 | 0.797 |
| semantic alone, head chunk only | 0.829 | 0.807 |

The grid was k ∈ {10, 30, 60, 100} × semantic weight ∈ {0.5, 1.0, 1.5}, with lexical weight
fixed at 1.0. The standard default (k=60, equal weights) was also the best cell on dev,
so the default was kept. Upweighting semantic hurt at every k. Max-over-chunks was kept
over head-only: it has higher P@10, slightly lower nDCG, and lets matches deep in the
detailed description surface. The difference is within noise.

## Held-out result and what it means

| split | lexical nDCG@10 | hybrid (MiniLM) nDCG@10 | mean diff | paired randomization p |
|---|---|---|---|---|
| dev | 0.904 | 0.938 | +0.034 | 0.18 |
| test | 0.925 | 0.897 | −0.028 | 0.054 |

Hybrid is not distinguishable from the tuned lexical ranker on either split. It loses on
test mostly on precise entity queries ("HER2-low breast cancer", "Experimental treatments
targeting BRCA1 or BRCA2", "KRAS G12D"). There, semantic neighbours that do not contain
the entity dilute an exact lexical match. On P@10 hybrid is equal or slightly better on
both splits.

Hybrid stays the API default because it degrades gracefully on vocabulary mismatch and
natural-language queries (dev natural-language nDCG 0.842 vs 0.698 lexical). `mode=lexical`
is one parameter away. The planned fix for the entity-query regression is entity-aware
weighting after M6 entity resolution: when the query resolves to a drug, gene or condition
identifier, lexical and identifier matches get more weight. It must be evaluated on a
fresh held-out set.
