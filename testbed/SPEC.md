# Test bed: shared spec of the demo app

One app, implemented twice (D10, D22, D28):

| | (a) `tfp-testbed-k8s` | (b) `tfp-testbed-compose` |
|---|---|---|
| Forge | GitLab | GitHub |
| Stack | Python 3.13, FastAPI | TypeScript, Node 24 |
| Database | Postgres 17 | Postgres 17 |
| Deploy target | k3d + Helm, namespaces `dev`/`qa`/`prod` | docker compose, one project per env |
| Frontend | none | static frontend, served separately from the API |

Both implement **this file**. Anything observable from outside (HTTP API, status codes, JSON
fields, database tables, baseline data, setting names, metric names and labels, log fields) is
identical in both. They differ only in what the table above names. A difference that is not in the
table is a bug in one of them.

This file is TFP's test equipment (D27). Each demo repo has a copy in `docs/testbed-spec.md`; change it
here, in TFP, and copy it over, never the other way round. How to reach and deploy each environment
is in [environments.md](environments.md).

## 1. The service: short links

A user creates a short link for a long URL, anyone who opens the short link is redirected to the
long URL, and each redirect counts as a hit. Small on purpose: it has a database, an HTTP API, a
read/write mix and one hot path (resolve), so metrics, slow queries and regressions mean something.
No users, no auth, no editing or deleting links (not needed by any phase yet).

## 2. HTTP API

One HTTP server, port `PORT` (default `8080`). JSON in and out (`application/json; charset=utf-8`),
timestamps in RFC 3339 UTC with milliseconds (`2026-01-01T00:00:00.000Z`). Errors always have the
body `{"error": "<code>", "message": "<text for humans>"}`; the `error` codes below are fixed.

### Link object
```json
{"slug": "seed-001", "url": "https://example.com/seed/001", "short_url": "http://localhost:8081/r/seed-001",
 "created_at": "2026-01-01T01:00:00.000Z", "hits": 10, "last_hit_at": "2026-01-01T01:09:00.000Z"}
```
`short_url` is `BASE_URL + "/r/" + slug`. `last_hit_at` is `null` when the link has no hits.

### Endpoints

| Method, path | Does | Success | Errors |
|---|---|---|---|
| `POST /api/links` | create a link. Body `{"url": "...", "slug": "..."}`, `slug` optional | `201` + link object, `Location: /api/links/<slug>` | `400 invalid_url`, `400 invalid_slug`, `409 slug_taken` |
| `GET /r/{slug}` | **resolve**: redirect and record a hit | `302`, `Location: <url>`, empty body | `404 not_found` |
| `GET /api/links?limit=&offset=` | list links, newest first (`created_at` desc, then `slug` asc) | `200 {"items": [link...], "total": <n>, "limit": <n>, "offset": <n>}` | `400 invalid_paging` |
| `GET /api/links/{slug}` | one link | `200` + link object | `404 not_found` |
| `GET /api/links/{slug}/stats` | hit stats of one link | `200` (below) | `404 not_found` |
| `GET /api/stats` | global stats | `200` (below) | |
| `GET /healthz` | liveness, does not touch the database | `200 {"status": "ok"}` | |
| `GET /readyz` | readiness: database reachable and migrated | `200 {"status": "ok"}` | `503 not_ready` |
| `GET /version` | what runs here | `200 {"version", "commit", "env", "project"}` | |
| `GET /metrics` | Prometheus text format (section 6) | `200` | |

Rules:
- `url`: absolute `http` or `https` URL, at most 2048 characters. Otherwise `400 invalid_url`.
- `slug`: `^[a-z0-9][a-z0-9-]{2,31}$` (3-32 characters). Otherwise `400 invalid_slug`. Without a
  slug the service generates one: 7 random characters from `[a-z0-9]`, retried on collision. Slugs
  starting with `seed-` are reserved for the baseline: `POST` with such a slug is `400 invalid_slug`.
- Paging: `limit` 1-100, default 20; `offset` >= 0, default 0. Anything else (including non-numbers)
  is `400 invalid_paging`.
- Resolve records the hit in the same transaction as it increments `links.hits` and sets
  `last_hit_at`. Requests for an unknown slug are not recorded. Resolve does not follow or check
  the target URL.
- `GET /api/links/{slug}/stats`:
  `{"slug", "hits", "last_hit_at", "hits_by_day": [{"date": "2026-12-01", "hits": 3}, ...]}`, exactly
  the last 7 UTC days including today, oldest first, days without hits as `0`.
- `GET /api/stats`: `{"links": <n>, "hits": <n>, "hits_24h": <n>, "top": [link...]}`, `top` = the 5
  links with most hits (ties: `slug` asc).
- Unknown paths: `404 not_found`. Wrong method on a known path: `405 method_not_allowed`.
- CORS: the API answers `Access-Control-Allow-Origin` for the origins in `CORS_ORIGINS`
  (comma-separated, default none). (b)'s frontend needs it; (a) leaves it empty.

### Frontend (b only)
A static site (HTML/CSS/JS, built at image build time) served by its own container, calling the API
at `API_BASE_URL` (injected at container start, not at build time, so one image serves every
environment). Three views: list (paged, 20 per page), create (form, shows the new short link or the
API error), stats (one link: total, last hit, the 7-day bars). No other features.

## 3. Data model

Postgres 17. Table and column names are fixed; indexes and the migration tool are each stack's
choice (Alembic or plain SQL in (a), any Node migration tool or plain SQL in (b)).

```sql
CREATE TABLE links (
  id          bigserial PRIMARY KEY,
  slug        text        NOT NULL UNIQUE,
  url         text        NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now(),
  hits        bigint      NOT NULL DEFAULT 0,      -- = number of rows in hits for this link
  last_hit_at timestamptz NULL
);
CREATE TABLE hits (
  id          bigserial PRIMARY KEY,
  link_id     bigint      NOT NULL REFERENCES links(id),
  at          timestamptz NOT NULL DEFAULT now(),
  user_agent  text        NULL,                     -- truncated to 256 characters
  referrer    text        NULL                      -- truncated to 256 characters
);
CREATE INDEX hits_link_at ON hits (link_id, at);
```

Migrations:
- run as a separate step before the new version starts serving (environments.md, section 5), not
  by every replica at startup;
- are **expand-only** (add tables, columns, indexes; never drop or rename in the same version that
  stops using them), so the previous version still runs on the new schema. Rollback is "deploy the
  previous version" and never rolls back the schema (04-delivery.md "Rollback").

## 4. Synthetic baseline dataset

A fixed dataset that both stacks produce identically. DEV is reset to it (D23); QA and PROD get it
once, when their database is empty, so `testbed/load` has links to resolve.

- **Links:** 50 links, `i` = 1..50, `nnn` = `i` with 3 digits (`001`):
  `slug = "seed-nnn"`, `url = "https://example.com/seed/nnn"`,
  `created_at = 2026-01-01T00:00:00Z + i hours`.
- **Hits:** link `i` has `10 * i` hits, `j` = 0..(10*i - 1):
  `at = created_at + j minutes`, `user_agent = "testbed-seed"`, `referrer = NULL`.
  `links.hits = 10 * i`, `links.last_hit_at` = the last hit's `at`.
- **Inserted in that order** (links by `i`, hits by `i` then `j`), so ids are the same too.
- **Check values** (both stacks have a test for them):
  `SELECT count(*), sum(hits) FROM links` -> `50, 12750`; `SELECT count(*) FROM hits` -> `12750`;
  `top` of `/api/stats` -> `seed-050` (500), `seed-049` (490), ... `seed-046` (460).

Commands (each stack names them in its SPEC.md; the harness calls them):
- `seed --if-empty`: load the baseline if `links` is empty, else do nothing. Used on every
  environment after migrations.
- `seed --reset`: empty `hits` and `links` (`TRUNCATE ... RESTART IDENTITY`), then load the
  baseline, in one transaction. **Refuses** with exit code 2 unless `APP_ENV=dev`, so a QA or
  PROD database can't be reset by mistake.

## 5. Fault injection

Built in (D28) so later phases (watch periods, rollback, ops loop) have something to find. Set per
environment through these settings (environment variables), read at startup. All default to off.
Switching a fault means redeploying the same version with other settings (environments.md, section 6).

| Setting | Values | Effect |
|---|---|---|
| `FAULT_ERROR_RATE` | `0`-`1`, default `0` | That fraction of requests is answered with `500 {"error": "injected_fault"}` before any database work |
| `FAULT_LATENCY_MS` | integer >= 0, default `0` | Every request waits this long before it is handled |
| `FAULT_LATENCY_JITTER_MS` | integer >= 0, default `0` | Plus a uniformly random 0..this, per request |
| `FAULT_SLOW_QUERY_MS` | integer >= 0, default `0` | The resolve lookup runs in the database with an added `pg_sleep(ms / 1000.0)` in the same statement, so the time shows up as a database span and in `shortlinks_db_query_duration_seconds`, not as app time |
| `FAULT_ROUTES` | `all` (default) or `resolve` | Which requests the faults apply to: all API and resolve requests, or only `GET /r/{slug}` |

- Faults never apply to `/healthz`, `/readyz`, `/version`, `/metrics`, so a faulty version still
  deploys and is still observed.
- Invalid values make the service refuse to start (exit code 1, a log line naming the setting).
- Every injected fault is visible: `shortlinks_faults_active` reports the settings,
  `shortlinks_faults_injected_total` counts them, the request's span gets the attribute
  `testbed.fault` (`error`, `latency`, `slow_query`) and its log line the field `fault`.

## 6. Signals

Every environment of both projects emits the same signals (D21), so one Grafana dashboard and one set
of queries work for all six environments. The harness (`tb-harness`) runs the receiving side.

### Settings
| Setting | Example | Meaning |
|---|---|---|
| `APP_ENV` | `dev`, `qa`, `prod` | environment |
| `APP_VERSION` | `3f9c2a1b7d4e` | version (environments.md, section 3); set by the deploy, not baked into code |
| `APP_COMMIT` | full sha | commit the image was built from |
| `TESTBED_PROJECT` | `a`, `b` | which demo project |
| `DATABASE_URL` | `postgres://...` | database |
| `BASE_URL` | `http://localhost:8081` | used for `short_url` |
| `PORT` | `8080` | HTTP port |
| `LOG_LEVEL` | `info` | `debug`, `info`, `warn`, `error` |
| `CORS_ORIGINS` | `http://localhost:8191` | section 2 |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | `http://otel-collector:4318` | OTLP/HTTP; unset = no trace export (tests) |
| `FAULT_*` | | section 5 |

### Traces (OpenTelemetry)
- Export with OTLP/HTTP to `OTEL_EXPORTER_OTLP_ENDPOINT`, standard OTel SDK of the stack, W3C
  `traceparent` propagation, always sample (the load is small).
- Resource: `service.name=shortlinks`, `service.namespace=testbed-<project>`,
  `service.version=<APP_VERSION>`, `deployment.environment.name=<APP_ENV>`, `testbed.project=<project>`.
- Spans: one server span per HTTP request (named `<METHOD> <route>`, `http.route` = the route
  template below), one client span per database statement (`db.system.name=postgresql`), and an
  internal span `link.resolve` around the resolve lookup and hit insert. Errors (5xx) set the span
  status to error.

### Metrics (Prometheus)
Exposed at `GET /metrics`. Names, types, labels and buckets are fixed; label values are lowercase.
The `project` and `env` labels are **not** set by the app: the harness adds them when it scrapes
(target labels), so the app can't get them wrong.

| Metric | Type | Labels | Meaning |
|---|---|---|---|
| `http_server_requests_total` | counter | `method`, `route`, `status` | every request except `/metrics`, `/healthz`, `/readyz` |
| `http_server_request_duration_seconds` | histogram | `method`, `route`, `status` | same requests; buckets `0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10` |
| `shortlinks_links_created_total` | counter | | links created via the API (not the seed) |
| `shortlinks_redirects_total` | counter | `result` = `found`, `not_found` | resolve outcomes (injected errors not included) |
| `shortlinks_db_query_duration_seconds` | histogram | `query` = `resolve`, `insert_hit`, `create_link`, `list_links`, `get_link`, `link_stats`, `global_stats` | database time per logical query; same buckets |
| `shortlinks_faults_active` | gauge | `fault` = `error_rate`, `latency_ms`, `latency_jitter_ms`, `slow_query_ms` | the configured value (0 = off) |
| `shortlinks_faults_injected_total` | counter | `fault` = `error`, `latency`, `slow_query` | faults actually injected |
| `shortlinks_build_info` | gauge, always 1 | `version`, `commit` | what runs |

`route` is the route template, never the raw path (bounded cardinality): `/api/links`,
`/api/links/{slug}`, `/api/links/{slug}/stats`, `/api/stats`, `/r/{slug}`, `/version`, and
`unmatched` for 404s on unknown paths. `status` is the numeric code (`200`, `302`, `500`).
Runtime metrics of the stack (process, GC, event loop) may be exposed in addition, under their usual
names.

### Logs (JSON to Loki)
- One JSON object per line on **stdout**, nothing else on stdout (startup banners go to stderr or
  are JSON too). The harness collects stdout and ships it to Loki; the app does not talk to Loki.
- Fields on every line: `ts` (RFC 3339 UTC, milliseconds), `level` (`debug`/`info`/`warn`/`error`),
  `msg`, `service` (`shortlinks`), `version`, `env`, `project`, and `trace_id`, `span_id` when inside a
  request (hex, as in the trace, so Grafana can jump from a log line to the trace).
- One line per HTTP request (`msg: "request"`, level `info`, `error` for 5xx) with `method`, `route`,
  `path`, `status`, `duration_ms`, and `fault` when one was injected. Not for `/metrics`,
  `/healthz`, `/readyz`.
- Startup (`msg: "started"`, with the effective non-secret settings including faults), migration and
  seed runs, and every unhandled error (`level: error`, with `error.type`, `error.message`,
  `error.stack`) are logged too. Never log `DATABASE_URL` or other secrets.
- Loki labels (set by the harness, low cardinality): `project`, `env`, `service`, `level`.

## 7. Tests every implementation has

In the repo's `.taskcheck` (fast, < 2 min), against a real Postgres (a disposable container; no
SQLite, no mocks for the database):
- every endpoint and error code in section 2, including paging limits and reserved slugs;
- the baseline check values in section 4, and that `seed --reset` refuses outside `dev`;
- each fault switch in section 5 (error rate 1 -> 500 and counter incremented; latency; slow query
  shows up in `shortlinks_db_query_duration_seconds`; `FAULT_ROUTES=resolve` leaves the API alone);
- `/metrics` contains every metric name of section 6 with its labels, and a request log line has
  every required field.
