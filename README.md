# TrialGraph

Biomedical intelligence and clinical trial search: hybrid (lexical + semantic) retrieval over
ClinicalTrials.gov, enriched with PubMed literature and Open Targets entities, with an
evidence-backed knowledge graph.

> Status: the ten roadmap milestones ([`docs/ROADMAP.md`](docs/ROADMAP.md)) are complete. Of the
> five numeric targets, three are met, the entity count is not, and the relationship count is
> met only by counting every graph edge. Results, limitations and next steps are in
> [`docs/FINAL_ANALYSIS.md`](docs/FINAL_ANALYSIS.md); how each step was verified is in
> [`DEVELOPMENT.md`](DEVELOPMENT.md). It has not been deployed publicly.

TrialGraph is a research tool over public registry and literature data. It is **not** medical
advice and does not recommend treatments.

## Documentation

| Document | What it covers |
|---|---|
| [`docs/FINAL_ANALYSIS.md`](docs/FINAL_ANALYSIS.md) | What was built, results against the targets, limitations and next steps: start here |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Components, data pipeline, entity resolution, request path, search and graph flows (diagrams) |
| [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) | Running it on one host with Docker Compose: configuration, loading data, TLS, backups, upgrades |
| [`docs/DATABASE.md`](docs/DATABASE.md) | Schema and storage decisions |
| [`docs/DATA_SOURCES.md`](docs/DATA_SOURCES.md) | Sources, licences and terms |
| [`docs/BENCHMARKS.md`](docs/BENCHMARKS.md) | Retrieval quality and latency measurements, with how to reproduce them |
| [`docs/SECURITY.md`](docs/SECURITY.md) | Security review: what was checked, fixed and not covered |
| [`docs/adr/`](docs/adr/) | Architecture decision records |
| [`DEVELOPMENT.md`](DEVELOPMENT.md) | Milestone log with how each step was verified, measured results, known issues |
