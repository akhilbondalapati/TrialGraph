# Development log

Living status document. Every "done" item lists how it was verified.

## Environment used so far
- macOS (Apple M3 Pro, 11 cores, 18 GB RAM), Python 3.12.4 (uv 0.14), Node 25 / npm 11.
- Local PostgreSQL 18.7 + pgvector 1.0.0 (Homebrew) on port 5433 for development/tests.
- Docker 29.5 via Colima for the Compose stack (`pgvector/pgvector:pg18`).

## Milestones
| # | Milestone | Status |
|---|---|---|
| 1 | Foundation | ✅ done (see below) |
| 2 | ClinicalTrials.gov ingestion | ⏳ next |
| 3–10 | see docs/ROADMAP.md | not started |

### M1 — Foundation (verified 2026-12-25)
- `uv run pytest` → 4 passed (includes `/ready` against a migrated Postgres).
- `ruff check`, `ruff format --check`, `mypy app` → clean.
- Frontend: `npm run lint`, `npm test` (2 passed), `npm run build` → clean.
- `docker compose up -d --build` → db healthy, migration `0001` applied by the `migrate`
  service, api healthy, `GET :8080/ready` (through nginx) → `{"status":"ok",...}`, SPA deep
  link `/graph` → 200.
- CI workflow (`.github/workflows/ci.yml`) parses; it has **not run on GitHub yet** (no remote configured).

## Technical decisions
- ADR 0001: sync SQLAlchemy + psycopg 3 (docs/adr/0001-sync-sqlalchemy.md).
- TypeScript pinned to 6.0.x: TS 7 (native port) is not yet supported by typescript-eslint
  (peer range `<6.1`).
- Postgres 18 images mount the volume at `/var/lib/postgresql` (PG18 layout change).

## Known issues / blockers
- No GitHub remote yet: commits are local only.

## Next actions
- M2: ClinicalTrials.gov client, schema, normalizer, idempotent loader, checkpoints.
