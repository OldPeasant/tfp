# tfp-testbed-k8s: short links on Kubernetes

Demo project (a) of TFP's test bed (TFP decisions D10, D22, D28). It exists to test TFP against a
real project: a containerised web service with Postgres, deployed to Kubernetes, hosted on GitLab.
The app itself is deliberately small and uninteresting.

## What to build

**The contract is [docs/testbed-spec.md](docs/testbed-spec.md)** (API, data model, baseline
dataset, fault injection, signals, required tests) and
**[docs/testbed-environments.md](docs/testbed-environments.md)** (DEV/QA/PROD, ports, what a deploy
does). Both are copies of TFP's `testbed/`; don't edit them here. If they are wrong or unclear,
record an assumption and keep going; a human fixes them in TFP. Project (b), `tfp-testbed-compose`,
implements the same contract in TypeScript; behave exactly like it.

This file only adds what is specific to this project.

## Stack

| | |
|---|---|
| Language | Python 3.13 |
| Packages | uv (`pyproject.toml`, `uv.lock` committed) |
| Web | FastAPI on uvicorn |
| Database | Postgres 17 via psycopg 3; migrations with Alembic |
| Signals | `opentelemetry-sdk` + OTLP/HTTP exporter + FastAPI and psycopg instrumentation; `prometheus-client`; JSON logs from the standard `logging` module with a JSON formatter |
| Tests | pytest, pytest-cov; a disposable Postgres container started by the test setup (Docker) |
| Lint | ruff (lint + format check) |
| Image | one `Dockerfile`, entrypoint `shortlinks` |
| Deploy | Helm chart in `deploy/helm/shortlinks`, k3d locally |
| CI | GitLab CI, thin: it calls `scripts/` only |

## Layout

```
src/shortlinks/        app package (api, db, seed, faults, observability, cli)
migrations/            Alembic
tests/                 pytest
deploy/helm/shortlinks Helm chart; deploy/helm/values-<env>.yaml per environment
scripts/               check.sh, ci/*.sh: everything CI and .taskcheck run
Dockerfile
.gitlab-ci.yml
docs/ARCHITECTURE.md   how to install, run, test, measure coverage
```

## Commands

The image's entrypoint is the `shortlinks` CLI; the harness and the chart call it:

| Command | Does |
|---|---|
| `shortlinks serve` | run the API (default command of the image) |
| `shortlinks migrate` | apply migrations, exit |
| `shortlinks seed --if-empty` / `--reset` | baseline dataset (testbed-spec section 4) |

Locally: `uv run shortlinks ...`. `sh .taskcheck` runs lint and tests (< 2 min).

## Out of scope

Anything not in the contract: users, auth, editing or deleting links, a frontend, cloud deployment
(waits for TFP's Q23), TFP's own phase features (they come from TFP, not from this repo).
