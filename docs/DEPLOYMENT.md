# Deploying TrialGraph

This guide runs TrialGraph on one host with Docker Compose: PostgreSQL with pgvector, the
FastAPI service and the nginx-served web app. It provisions nothing: no cloud account, no
paid service and no API key is needed.

Sections 2–4 and the backup and restore commands were run on 2026-12-26, from empty volumes
to a working search, graph and restore, on macOS (Colima: a Linux arm64 VM with 4 CPUs and
6 GB of memory). That run used its own project name and port (`-p tgdeploy`, port 8090) and
a filled-in copy of `.env.example`. What it did not cover is listed at the end.

TrialGraph serves public research data. It is not medical advice and must not be presented
as a source of treatment recommendations.

## Topology

```mermaid
flowchart LR
  U[Users] -->|HTTPS| TLS[your TLS proxy<br/>or load balancer]
  TLS -->|HTTP :WEB_PORT| WEB
  subgraph host["Docker Compose project"]
    WEB[web: nginx<br/>static app, rate limit,<br/>security headers] -->|/api, /health, /ready| API[api: FastAPI<br/>uvicorn, 2 workers]
    API --> DB[(db: PostgreSQL 18<br/>+ pgvector)]
    MIG[migrate: alembic upgrade head<br/>runs once per start] --> DB
    JOB[operator jobs:<br/>docker compose exec api trialgraph …] --> DB
    DB --- V1[(volume pgdata)]
    API --- V2[(volume models<br/>embedding model cache)]
  end
  JOB -->|HTTPS, while loading| SRC([ClinicalTrials.gov, NCBI,<br/>Open Targets])
  API -.->|HTTPS at start,<br/>unless HF_HUB_OFFLINE=1| HF([Hugging Face<br/>model download])
```

- Only `web` publishes a port (`WEB_PORT`, default 8080) with the production override.
  The API and the database are reachable only inside the Compose network.
- `migrate` applies database migrations and exits; `api` starts only after it succeeds.
- Data is loaded by running the `trialgraph` CLI inside the `api` container. The API calls
  no external service while serving requests. At its first start it downloads the embedding
  model (88 MB) into the `models` volume; on later starts it only checks the model's
  metadata, which `HF_HUB_OFFLINE=1` turns off.

The application's internals are in [`ARCHITECTURE.md`](ARCHITECTURE.md).

## Requirements

- **Docker Engine with Compose v2.24 or later** (the production override uses `!reset`).
  Verified with Docker 29.5 and Compose 5.8.1 (Colima on macOS, Linux arm64 VM).
- **Disk.** Images: API 2.2 GB, PostgreSQL 0.7 GB, web 0.08 GB; building the API image
  needs a few GB of build cache on top. Data: the dev corpus is a 291 MB database (an 80 MB
  compressed dump); the full corpus (188,028 trials) is a 7 GB database. Backups need room
  for a compressed dump on top.
- **Memory.** With the dev corpus the containers used about 1.5 GB: the API about 1 GB (two
  workers, each holding the embedding model) and PostgreSQL about 0.4 GB. Plan for at least
  4 GB on the host. The full corpus has only been run outside Docker, on an 18 GB machine,
  where the operating system's file cache held most of the 7 GB database
  ([`BENCHMARKS.md`](BENCHMARKS.md) section 5).
- **Outbound HTTPS** while loading data (ClinicalTrials.gov, NCBI, Open Targets) and at the
  API's first start (Hugging Face, for the 88 MB model). Serving needs none of it.

## 1. Configure

```bash
git clone https://github.com/akhilbondalapati/TrialGraph.git
cd TrialGraph
cp .env.example .env
```

Edit `.env`:

| Variable | Set it to |
|---|---|
| `COMPOSE_FILE` | `docker-compose.yml:docker-compose.prod.yml`, so every `docker compose` command uses the production override |
| `POSTGRES_PASSWORD` | a long random value, e.g. the output of `openssl rand -hex 24`. The production override refuses to start without one |
| `INSTALL_ML` | `1`. Without the ML extra the API cannot encode queries, and semantic and hybrid search (the default mode) fail |
| `WEB_PORT` | the port your TLS proxy forwards to (default 8080) |
| `NCBI_API_KEY` | optional; raises the PubMed rate limit from 3 to 10 requests/s |
| `NCBI_EMAIL` | optional; sent to NCBI with every request if set, so leave it empty unless you want that |
| `HF_HUB_OFFLINE` | `0` for the first start, which downloads the model; then `1`, so the API never contacts Hugging Face again (apply with `docker compose up -d`) |

`.env` is git-ignored. Never commit it. `DB_PORT` and `API_PORT` have no effect with the
production override, because those ports are not published.

Set `POSTGRES_PASSWORD` before the first `docker compose up`. PostgreSQL reads it only when
it initializes an empty data volume; afterwards, changing it in `.env` makes `migrate` fail
with "password authentication failed". Compose names the project `trialgraph`, so on a
machine that has already run the development stack the production stack reuses that stack's
`trialgraph_pgdata` volume and its old password. Either start with a fresh volume (a
different project name with `docker compose -p <name>`, or remove the old volume once you
no longer need its data), or change the role's password inside the database to match
(`ALTER ROLE trialgraph PASSWORD '…'`).

## 2. Build and start

```bash
docker compose up -d --build
docker compose ps
```

`docker compose up` builds the images (under 2 minutes on the test machine, after the base
images were pulled), starts PostgreSQL, applies the migrations, then starts the API and
nginx once each dependency is healthy. The first start of the API downloads the embedding
model into the `models` volume. The API was healthy about 30 s after `up`; each of its two
workers loads the model, in 12.7 s the first time and 2.3 s from the volume. Expected
`docker compose ps`:

```text
api   Up (healthy)   8000/tcp
db    Up (healthy)   5432/tcp
web   Up (healthy)   0.0.0.0:8080->80/tcp
```

`migrate` is not listed: it exits after applying the migrations.

## 3. Load data

The database starts empty. Load data with the CLI inside the `api` container, in this
order. Each step can be re-run; a failed ingestion continues with `ingest resume`.

```bash
docker compose exec api trialgraph ingest dev            # or: ingest full
docker compose exec api trialgraph enrich publications
docker compose exec api trialgraph embed --model minilm
docker compose exec api trialgraph enrich entities
docker compose exec api trialgraph graph build
```

Measured with the dev profile on the test machine:

| Step | Result | Time |
|---|---|---|
| `ingest dev` | 4,653 trials from 15 topic queries, 0 rejected | 23 s |
| `enrich publications` | 7,371 of 7,375 cited PubMed records | 63 s |
| `embed --model minilm` | 9,869 chunks encoded on CPU, HNSW index built | about 200 s |
| `enrich entities` | 1,200 diseases, 1,118 drugs, 801 targets; 15,709 trial links; 33,651 relations | 654 s |
| `graph build` | 15,143 nodes, 75,061 edges | 3 s |

`ingest full` loads the scaled corpus instead: every interventional drug or biological
trial that started in 2008 or later (188,028 trials when it was run). Outside Docker that
took about 10 minutes to ingest, over 20 minutes for PubMed, 14 minutes for embeddings on
an Apple GPU (CPU will be several times slower) and 1.1–1.6 hours for Open Targets
([`BENCHMARKS.md`](BENCHMARKS.md) section 4). For a bulk load, add `--rebuild-index` to
`embed`: it drops the HNSW index and builds it once at the end, which is faster.

The jobs call public APIs at modest, fixed rates (ClinicalTrials.gov 5/s, Open Targets
2/s, NCBI 3/s, or 10/s with an API key). Leave those limits as they are.

## 4. Check it

```bash
curl -s http://localhost:8080/ready
# {"status":"ok","checks":{"database":"ok","pgvector":"ok","pg_trgm":"ok","migration":"0008"}}
curl -s "http://localhost:8080/api/v1/search?q=KRAS%20G12C%20lung%20cancer&page_size=3"
```

The search should return `"mode": "hybrid"` with results. Then open
`http://localhost:8080/` in a browser: search, open a trial, open the graph explorer and the
analytics page. The status dot in the header turns green ("API ready") when `/ready` passes.

On the test machine the KRAS query returned 893 trials, ranked in 29 ms inside the API.

## 5. Put it on the internet

The shipped nginx listens on plain HTTP and is meant to sit behind a TLS terminator that
you run: a reverse proxy on the host (Caddy, nginx, Traefik) or your platform's load
balancer. Before exposing it:

- **TLS.** Terminate HTTPS in front of `web` and forward to `WEB_PORT`. Once HTTPS works,
  add `Strict-Transport-Security` (at the TLS proxy, or in
  `frontend/nginx-security-headers.conf`).
- **Client addresses.** nginx rate-limits by client IP. Behind another proxy every request
  comes from the proxy's address, so all users share one limit. Configure nginx's
  `real_ip` module (`set_real_ip_from <proxy address>; real_ip_header X-Forwarded-For;`)
  in `frontend/nginx.conf`, and make sure the proxy sets that header.
- **Do not publish the API or database ports.** The development compose file publishes
  both; the production override removes them. The rate limit lives only in nginx.
- **Same origin.** The web app calls `/api` on its own origin, so no CORS configuration is
  needed. If you build the frontend with `VITE_API_BASE_URL` pointing elsewhere, read the
  note in [`SECURITY.md`](SECURITY.md).

What the security review covered and what it did not is in [`SECURITY.md`](SECURITY.md).

## 6. Operate it

### Keep data current

```bash
docker compose exec api trialgraph ingest incremental    # studies updated since the last run
docker compose exec api trialgraph enrich publications
docker compose exec api trialgraph embed --model minilm
docker compose exec api trialgraph enrich entities
docker compose exec api trialgraph graph build
```

Nothing schedules this for you. To run it nightly, call these commands from the host's
scheduler (cron, a systemd timer) with `-T` after `exec` (no terminal), and alert on a
non-zero exit. `/graph/stats` shows when the graph was last built.

### Upgrade

```bash
git pull
docker compose up -d --build
```

`migrate` applies new migrations before the new API starts. Take a backup first: the
migrations have downgrade steps, but a downgrade drops the tables and data the migration
added, so rolling back means restoring the backup.

### Back up and restore

```bash
docker compose exec -T db pg_dump -U trialgraph -Fc --create trialgraph > trialgraph-$(date +%F).dump
```

`--create` matters: it includes the database's own settings, among them the
`random_page_cost = 1.1` that migration 0008 sets. A dump without it restores fine but
loses that setting, and at full-corpus scale broad searches become 2–13× slower (ADR 0008).

To restore, first check that the dump is readable; this must list the tables and exit
without an error (an empty or truncated file fails here):

```bash
docker compose exec -T db pg_restore --list < trialgraph-2026-12-26.dump | grep "TABLE DATA"
```

Then stop the services that use the database, move the current database aside, restore,
and start them again:

```bash
docker compose stop api web
docker compose exec -T db psql -U trialgraph -d postgres -c "ALTER DATABASE trialgraph RENAME TO trialgraph_previous"
docker compose exec -T db pg_restore -U trialgraph --create -d postgres < trialgraph-2026-12-26.dump
docker compose up -d
```

If `pg_restore` fails, drop any partly restored `trialgraph` database
(`docker compose exec -T db dropdb -U trialgraph --if-exists trialgraph`), rename
`trialgraph_previous` back to `trialgraph` the same way, and run `docker compose up -d`.
Once `/ready` and a search work, drop the old copy:

```bash
docker compose exec -T db dropdb -U trialgraph trialgraph_previous
```

Both paths (a good dump, and an empty file followed by the rollback) were run on the test
stack.

The models volume needs no backup: with `HF_HUB_OFFLINE=0` the API downloads the model
again if the volume is empty. The
raw source payloads are inside the database, so a dump is a complete backup; everything
else (search statistics, embeddings, graph) is in it too and need not be rebuilt.

### Logs and health

- `docker compose logs -f api` shows one JSON object per line, with the request id,
  method, path, status and duration of each request.
- `GET /health` answers if the process is up; `GET /ready` checks the database, the
  `vector` and `pg_trgm` extensions and the migration revision, and returns 503 if any is
  missing. Docker uses `/health` for the container health check.
- Every response carries `X-Request-ID`; quote it when reporting a problem.

## Configuration reference

The API reads `TRIALGRAPH_*` environment variables (`backend/app/core/config.py`). Compose
sets the database URL, CORS origins, NCBI settings, embedding model and `HF_HOME` from `.env`;
the others keep their defaults unless you add them to the `api` service's `environment`.

| Variable | Default | Meaning |
|---|---|---|
| `TRIALGRAPH_DATABASE_URL` | set by Compose | SQLAlchemy URL (`postgresql+psycopg://…`) |
| `TRIALGRAPH_DB_STATEMENT_TIMEOUT_MS` | 5000 | server-side timeout for every API query |
| `TRIALGRAPH_DB_POOL_SIZE` / `_MAX_OVERFLOW` | 10 / 10 | connections per API worker |
| `TRIALGRAPH_CORS_ORIGINS` | set by Compose | JSON list of origins allowed to call the API from another origin |
| `TRIALGRAPH_LOG_LEVEL` / `_LOG_JSON` | INFO / true | API logging |
| `TRIALGRAPH_EMBEDDING_MODEL` | all-MiniLM-L6-v2 | model used to encode queries; it must match a model you ran `embed` for |
| `TRIALGRAPH_PRELOAD_EMBEDDING_MODEL` | true | load the model at startup instead of on the first search |
| `HF_HUB_OFFLINE` | 0 (from `.env`) | 1 = load the model only from the `models` volume |
| `TRIALGRAPH_NCBI_API_KEY` / `_NCBI_EMAIL` | unset | PubMed identification (from `NCBI_API_KEY` / `NCBI_EMAIL`) |
| `TRIALGRAPH_CTGOV_REQUESTS_PER_SECOND` | 5 | client-side limit for ClinicalTrials.gov |
| `TRIALGRAPH_OPENTARGETS_REQUESTS_PER_SECOND` | 2 | client-side limit for Open Targets |

PostgreSQL runs with `shared_buffers=512MB`, `work_mem=32MB` and
`maintenance_work_mem=512MB` (`docker-compose.yml`). Migration 0008 sets
`random_page_cost = 1.1`, which assumes SSD storage; reset it on spinning disks
([`DATABASE.md`](DATABASE.md)).

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `POSTGRES_PASSWORD must be set` | The production override requires it. Set it in `.env` |
| `migrate` exits with `password authentication failed` | The data volume was initialized with another password, which PostgreSQL keeps. See the note under step 1 |
| Search returns 503 `semantic_index_missing` | No embeddings yet for the configured model. Run `trialgraph embed --model minilm` (step 3) |
| `embed` fails with `could not resize shared memory segment` | The database container has Docker's default 64 MB `/dev/shm`. `docker-compose.yml` sets `shm_size: 1gb`; keep it if you change the file |
| API log shows `embedding_model_preload` with `"ok": false` | The model could not be loaded. Check that `HF_HUB_OFFLINE` is `0` until the model has been downloaded, that huggingface.co is reachable on that first start, and that `INSTALL_ML=1` was set when the image was built (`docker compose build api`) |
| The API cannot write to `/models` (permission denied) | The volume was created by an older image, before `/models` was owned by the API user. Remove it (`docker compose down`, then `docker volume rm <project>_models`) and start again |
| Graph pages show old data | `graph build` was not run after `enrich entities`. Run it; `/graph/stats` shows the build time |
| Many 429 responses for all users at once | nginx sees every request coming from your proxy's address. Configure `real_ip` (section 5) |
| `ingest` stopped with an error | Run `docker compose exec api trialgraph ingest resume`; it continues from the last saved page |

## What this guide has not verified

- **TLS and a public host.** No TLS proxy, domain or cloud host was set up; section 5 is
  guidance only.
- **The full corpus in Docker.** Only the dev corpus was loaded into the Compose stack.
  The 188k-trial corpus was built and benchmarked with PostgreSQL running natively.
- **x86-64.** The images were built and run on arm64 only.
- **A fresh clone.** The images were built from the working tree; `git clone` and
  `cp .env.example .env` were not run as written.
- **Upgrades across releases.** `migrate` was run on an empty database; upgrading a loaded
  database from an older image was not exercised.
- **Long-running operation:** scheduled updates, log rotation and monitoring are described,
  not tested.
