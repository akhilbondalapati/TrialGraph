# Benchmarks

| script | what it measures |
|---|---|
| `run_latency.py` | end-to-end API latency (client + server-side), cold vs warm passes, per mode |
| `run_eval.py` | retrieval quality (P@5, P@10, R@10, MRR, nDCG@10) per mode on judged queries |
| `build_qrels.py` | graded relevance labels over the whole corpus from `eval/queries.json` criteria + `eval/overrides.json` |
| `pool_for_review.py` | blind review pool: top-10 results of all systems that the rules graded 0, without system names |
| `tune_fusion.py` | dev-split-only experiments (RRF k, weights, chunk aggregation); never run on test |
| `significance.py` | paired randomization test between two systems in an eval results file |

Results are written to `results/` as JSON with run metadata (date, hardware, corpus counts,
concurrency). Summaries are copied into `docs/BENCHMARKS.md` by hand only after a run.
