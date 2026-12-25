# Benchmarks

| script | what it measures |
|---|---|
| `run_latency.py` | end-to-end API latency (client + server-side), cold vs warm passes, per mode |
| `run_eval.py` | retrieval quality (P@5, P@10, R@10, MRR, nDCG@10) per mode on judged queries |

Results are written to `results/` as JSON with run metadata (date, hardware, corpus counts,
concurrency). Summaries are copied into `docs/BENCHMARKS.md` by hand only after a run.
