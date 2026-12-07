---
title: Python project skeleton, check with lint and tests against Postgres
status: todo
owner:
deps: []
touches: [pyproject.toml,uv.lock,src/shortlinks/__init__.py,src/shortlinks/cli.py,tests/conftest.py,tests/test_smoke.py,scripts/check.sh,.taskcheck,Dockerfile,.dockerignore,docs/ARCHITECTURE.md]
prio: 1
---
## Goal

Every later task has one fast check: lint plus tests against a real, disposable Postgres.

## Acceptance criteria
- [ ] `pyproject.toml` (Python 3.13, uv, `uv.lock` committed) with FastAPI, psycopg 3, Alembic,
      pytest, pytest-cov, ruff. A `shortlinks` CLI with `serve`, `migrate`, `seed` subcommands (stubs
      that exit non-zero with "not implemented" are fine except `serve`, which answers `/healthz`).
- [ ] `tests/conftest.py` starts a disposable Postgres 17 container (Docker) once per test run and
      gives tests an empty database; one smoke test uses it.
- [ ] `scripts/check.sh` runs `ruff check`, `ruff format --check` and pytest; `.taskcheck` calls it.
      It passes on a clean clone and takes < 2 min (time recorded in the evidence).
- [ ] `Dockerfile` builds the image (`docker build .`), entrypoint `shortlinks`, default command
      `serve`, runs as non-root.
- [ ] `docs/ARCHITECTURE.md`: install (Linux/macOS), run, test, coverage command
      (`pytest --cov`, where the report goes), env vars of `docs/testbed-spec.md` section 6.

## Notes
- Project `SPEC.md` "Stack" and "Layout".
