# Security review (M10)

Scope: the read-only HTTP API (FastAPI), the web app (React, served by nginx), the Docker
Compose deployment files, the dependencies, and the repository history. Reviewed 2026-12-26
by Claude, an AI model, with automated tests; this is not a third-party audit or a penetration test.

## What TrialGraph exposes

- Public research data only (ClinicalTrials.gov, PubMed, Open Targets, ChEMBL); no accounts,
  no personal data, no writes. Every API route is `GET`; other methods get 405.
- The database holds only that data. The API connects with one role and runs every
  statement under a 5 s `statement_timeout` (checked: it is applied on every pooled connection).
- In `docker-compose.prod.yml` only the web container publishes a port; the database and API are
  reachable only through nginx. The production database password is required, not defaulted.

## Checks and results

| Area | How it was checked | Result |
|---|---|---|
| SQL injection | Code review of every raw SQL string; tests sending SQL and tsquery syntax (`'; DROP TABLE`, `' OR 1=1`, `& \| ! ( ) : *`) to search and entity lookup | All user input is a bound parameter. Lexemes come from PostgreSQL's own `to_tsvector` and are quoted. `LIKE` filters use `autoescape`, so `%` and `_` match literally |
| Input bounds | Inventory of every query/path parameter; probes with oversized values | All numeric parameters have ranges; `q` ≤ 300 chars; result window ≤ 1,000; graph depth, fan-out, nodes, edges and path search are capped. **Fixed:** free-text filter values had no length cap (now ≤ 200 chars, ≤ 20 values) |
| Malformed input | Probes with NUL bytes, path traversal, malformed ids | **Fixed:** a NUL byte (`?q=%00`) reached PostgreSQL and returned a plain-text 500; now rejected with a 422. Malformed node keys, NCT ids and ids with `../` were already rejected with 422 |
| Error responses | Test with an endpoint that raises | **Fixed:** unhandled errors returned Starlette's plain-text 500 without the request id; now they return the JSON error envelope with no internal detail, and are logged |
| Header reflection | Probe with a hostile `X-Request-ID` | **Fixed:** any client value, of any length, was echoed in the response and written to logs; now only `[A-Za-z0-9._-]{1,64}` is echoed, otherwise a fresh id is used |
| Security headers (API) | Tests on every response | **Fixed:** none were set. Now `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` and `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'` (not on `/docs` and `/redoc`, which load Swagger UI / ReDoc from a CDN) |
| Security headers (web app) | `nginx -t` and `curl` against the deployment's nginx image with the new config (Docker); e2e tests under the same headers via `vite preview` | **Fixed:** none were set. Now a CSP that allows only same-origin scripts, styles, images, fonts and requests (Cytoscape's one inline stylesheet is allowed by its hash), plus `nosniff`, `DENY`, a referrer policy and a permissions policy. An e2e test opens every page and fails on any CSP violation. `server_tokens off` hides the nginx version |
| Rate limiting | Burst of 80 parallel requests through nginx (Docker) | **Added:** 10 requests/s per client IP with a burst of 40 on `/api`, `/health`, `/ready`; over the limit returns 429 with the JSON error envelope and `Retry-After`. Measured: 41 of 80 accepted, 39 rejected, accepted again after 1 s |
| CORS | Tests with allowed and unknown origins | Already correct: only configured origins, `GET` only, no credentials; unknown origins get no `Access-Control-Allow-Origin` and preflights are refused |
| XSS (web app) | Code review; database scan of every stored URL | React escapes all text; no `dangerouslySetInnerHTML`. No stored URL uses a non-http(s) scheme. **Hardened:** links built from data now render only for absolute http(s) URLs (unit test with `javascript:` and `data:`); external links use `rel="noreferrer noopener"` |
| Client retries | Code review | **Fixed:** React Query retried every failed request three times, including 404/422 (slow error pages, needless load). Now only 429, 5xx and network errors are retried |
| Dependencies | `pip-audit` on the 163 locked Python packages (`uv export`); `npm audit` | No known vulnerabilities on 2026-12-26 |
| Secrets | `git log --all -p` searched for token, key and private-key patterns; file names | None found. Passwords in the repo are placeholders (`.env.example`), the throwaway CI database, or the development default, which the production override replaces with a required value |
| Containers | Dockerfiles; `docker run` checks of the built image (2026-12-26) | The API runs as an unprivileged user (uid 10001). **Hardened:** its code and virtualenv are root-owned, so the API process cannot modify them. It can write the model cache (`/models`), its home directory and `/tmp`. The web image is the stock nginx image serving static files |

Tests: `backend/tests/test_security.py` (20 tests), `frontend/e2e/security.spec.ts`,
`frontend/src/securityHeaders.test.ts` (nginx and the e2e server serve identical headers),
`frontend/src/components/ui.test.tsx`, `frontend/src/api/queryClient.test.ts`.

## Not covered, and what a public deployment still needs

- **An API on another origin.** The web app's CSP allows requests only to its own origin, which
  is how the shipped nginx serves it (`/api` proxied). A build with `VITE_API_BASE_URL` on another
  origin must add that origin to `connect-src` in `frontend/nginx-security-headers.conf`;
  `npm run build` prints a warning when it is set, and `vite preview` adds it automatically.

- **TLS and HSTS.** The nginx config listens on plain HTTP. A public deployment needs TLS in
  front of it (a reverse proxy or the host's load balancer) and then
  `Strict-Transport-Security`.
- **Rate limiting when the API is exposed directly.** The limit lives in nginx. The development
  compose file publishes the API on port 8000 without it; do not expose that port publicly.
  Behind another proxy, the limit should key on the real client address (`real_ip` module),
  or every client shares one bucket.
- **Cost of expensive queries.** Bounds and the 5 s statement timeout limit one request; a
  determined client within the rate limit can still keep the database busy. Per-endpoint
  limits (stricter for `/graph/path` and `/graph/subgraph`) would be the next step.
- **Dependency drift.** The audits are a point in time; CI does not run them yet.
- **No penetration test, fuzzing campaign or third-party review** has been done.
