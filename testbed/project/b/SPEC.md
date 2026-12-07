# tfp-testbed-compose: short links on docker compose

Demo project (b) of TFP's test bed (TFP decisions D10, D22, D28). It exists to test TFP against a
real project without Kubernetes: an API with Postgres and a static frontend, deployed with docker
compose, hosted on GitHub. The app itself is deliberately small and uninteresting.

## What to build

**The contract is [docs/testbed-spec.md](docs/testbed-spec.md)** (API, data model, baseline
dataset, fault injection, signals, required tests, frontend) and
**[docs/testbed-environments.md](docs/testbed-environments.md)** (DEV/QA/PROD, ports, what a deploy
does). Both are copies of TFP's `testbed/`; don't edit them here. If they are wrong or unclear,
record an assumption and keep going; a human fixes them in TFP. Project (a), `tfp-testbed-k8s`,
implements the same contract in Python; behave exactly like it.

This file only adds what is specific to this project.

## Stack

| | |
|---|---|
| Language | TypeScript (strict), Node 24 LTS, pinned in `.nvmrc` and `package.json` `engines` |
| Packages | npm workspaces `api/` and `web/`, `package-lock.json` committed |
| API | Fastify; Postgres 17 via `pg`; migrations as plain SQL files run by a small migrate command (or `node-pg-migrate`) |
| Signals | `@opentelemetry/sdk-node` + OTLP/HTTP exporter + http/fastify/pg instrumentation; `prom-client`; JSON logs with pino |
| Frontend | Vite + TypeScript, no UI framework; built to static files, served by nginx; `API_BASE_URL` injected at container start (`/config.js`) |
| Tests | Vitest (+ `@vitest/coverage-v8`); API tests against a disposable Postgres container (Docker) |
| Lint | ESLint + `tsc --noEmit` for both workspaces |
| Images | `api/Dockerfile` (entrypoint `shortlinks`), `web/Dockerfile` |
| Deploy | `deploy/compose.yaml` + `deploy/<env>.env`, one compose project per environment |
| CI | GitHub Actions, thin: it calls `scripts/` only |

## Layout

```
api/src/            routes, db, seed, faults, observability, cli
api/migrations/     SQL migrations
api/test/           Vitest
web/src/            list, create, stats views
deploy/             compose.yaml, dev.env, qa.env, prod.env
scripts/            check.sh, ci/*.sh: everything CI and .taskcheck run
.github/workflows/
docs/ARCHITECTURE.md   how to install, run, test, measure coverage
```

## Commands

The API image's entrypoint is the `shortlinks` CLI; the harness and the compose file call it:

| Command | Does |
|---|---|
| `shortlinks serve` | run the API (default command of the image) |
| `shortlinks migrate` | apply migrations, exit |
| `shortlinks seed --if-empty` / `--reset` | baseline dataset (testbed-spec section 4) |

Locally: `npm run -w api cli -- <command>`. `sh .taskcheck` runs lint, typecheck and tests (< 2 min).

## Out of scope

Anything not in the contract: users, auth, editing or deleting links, serverless or cloud
deployment (waits for TFP's Q23), TFP's own phase features (they come from TFP, not from this repo).
