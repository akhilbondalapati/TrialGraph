# ADR 0003 — Default embedding model: all-MiniLM-L6-v2

Status: accepted (2026-12-25) · Revisit at M9 (50k+ corpus) and after M6 entity resolution

## Context

Semantic retrieval must run locally without a paid API, on a laptop CPU/GPU, under an
open licence. The question was whether a biomedical model beats general-purpose ones on
clinical-trial search. Three models were embedded over the same corpus (4,653 trials,
9,869 chunks, chunking `head+desc-v1`) and evaluated in the same harness.

| key | model (pinned revision) | licence | dim | max seq |
|---|---|---|---|---|
| `minilm` | sentence-transformers/all-MiniLM-L6-v2 @1110a24 | Apache-2.0 | 384 | 256 |
| `bge-small` | BAAI/bge-small-en-v1.5 @5c38ec7 | MIT | 384 | 512 |
| `pubmedbert` | NeuML/pubmedbert-base-embeddings @b79526d | Apache-2.0 | 768 | 512 |

MedCPT (NCBI) was excluded: its Hugging Face licence is "other" and was not reviewed.
All models load with `trust_remote_code=False` from safetensors.

## Measurements (Apple M3 Pro, MPS, 2026-12-25)

| model | encode 9,869 chunks | chunks/s | HNSW build | HNSW size | peak RSS |
|---|---|---|---|---|---|
| minilm | 23.6 s | 418 | 1.68 s | 19 MB | 850 MB |
| bge-small | 61.8 s | 160 | 1.88 s | 19 MB | 880 MB |
| pubmedbert | 159.4 s | 62 | 3.04 s | 39 MB | 1.18 GB |

Quality, nDCG@10 (21 queries per split; see `docs/BENCHMARKS.md` for the full table):

| model | semantic dev | semantic test | hybrid dev | hybrid test |
|---|---|---|---|---|
| minilm | 0.797 | 0.780 | **0.938** | 0.897 |
| bge-small | **0.825** | **0.869** | 0.911 | **0.904** |
| pubmedbert | 0.752 | 0.728 | 0.889 | 0.868 |

## Decision

Default `TRIALGRAPH_EMBEDDING_MODEL = sentence-transformers/all-MiniLM-L6-v2`.
The choice was made on the dev split, before the held-out split was scored, because it
had the best hybrid result on dev, is 2.6× faster to encode than bge-small, and needs the
least memory. The other two remain selectable per request (`model=bge-small|pubmedbert`)
when their embeddings exist.

## Consequences and honest caveats

- On the held-out split bge-small did slightly better, in both semantic and hybrid mode.
  None of the hybrid differences between models are statistically distinguishable with 21
  queries. I did not switch the default after seeing test results; doing so would turn the
  test split into a tuning set.
- The biomedical model (PubMedBERT embeddings) was the weakest on both splits. One
  plausible reason is that queries are short and keyword-like, and trial text is
  registry prose rather than abstracts. This is a finding about this corpus and query set,
  not a general claim about biomedical models.
- The test split has now been seen once. Any later change to retrieval needs a new
  held-out query set before claims are made from it.
- The relevance labels are rule-based plus an AI (Claude) second-pass review, not expert
  human judgments. See `benchmarks/eval/overrides.json`.
