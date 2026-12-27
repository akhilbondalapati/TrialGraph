# TrialGraph

Biomedical intelligence and clinical trial search: hybrid (lexical + semantic) retrieval over
ClinicalTrials.gov, enriched with PubMed literature and Open Targets entities, with an
evidence-backed knowledge graph.

> Status: under active development. See [`docs/ROADMAP.md`](docs/ROADMAP.md) and
> [`DEVELOPMENT.md`](DEVELOPMENT.md) for what is implemented and verified so far.

TrialGraph is a research tool over public registry and literature data. It is **not** medical
advice and does not recommend treatments.

## Documentation

| Document | What it covers |
|---|---|
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Components, data pipeline, entity resolution, request path, search and graph flows (diagrams) |
| [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) | Running it on one host with Docker Compose: configuration, loading data, TLS, backups, upgrades |
| [`docs/DATABASE.md`](docs/DATABASE.md) | Schema and storage decisions |
| [`docs/DATA_SOURCES.md`](docs/DATA_SOURCES.md) | Sources, licences and terms |
| [`docs/BENCHMARKS.md`](docs/BENCHMARKS.md) | Retrieval quality and latency measurements, with how to reproduce them |
| [`docs/SECURITY.md`](docs/SECURITY.md) | Security review: what was checked, fixed and not covered |
| [`docs/adr/`](docs/adr/) | Architecture decision records |
| [`DEVELOPMENT.md`](DEVELOPMENT.md) | Milestone log with how each step was verified, measured results, known issues |
