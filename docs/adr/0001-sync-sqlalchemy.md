# ADR 0001 — Synchronous SQLAlchemy + psycopg 3 behind FastAPI's threadpool

**Status:** accepted · 2026-12-25

## Context
The API serves short, index-backed read queries (search candidates, batched hydration, graph
neighborhoods). Semantic search also needs a CPU-bound query embedding. Ingestion is a batch
process dominated by network I/O against rate-limited APIs.

## Decision
Use SQLAlchemy 2.0 in synchronous mode with psycopg 3. FastAPI runs `def` endpoints in a
worker threadpool; the connection pool (default 10 + 10 overflow) bounds DB concurrency, and
each API connection sets `statement_timeout` server-side so a pathological query cannot hold a
connection indefinitely.

## Consequences
- Simpler code and tests (no async session lifecycles; the test harness wraps each test in a
  rolled-back transaction).
- Throughput per worker is bounded by threadpool size (40 by default); scale out with
  `uvicorn --workers`. Async would reduce per-request memory under very high concurrency, which
  is not this workload; revisit if benchmarks show threadpool saturation.
- Embedding inference runs in the same threadpool and releases the GIL inside torch.
