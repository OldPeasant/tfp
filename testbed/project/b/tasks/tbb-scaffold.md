---
title: TypeScript workspaces skeleton, check with lint, typecheck and tests against Postgres
status: todo
owner:
deps: []
touches: [package.json,package-lock.json,.nvmrc,tsconfig.base.json,eslint.config.js,api/package.json,api/tsconfig.json,api/src/cli.ts,api/test/setup.ts,api/test/smoke.test.ts,api/Dockerfile,web/package.json,web/tsconfig.json,web/Dockerfile,scripts/check.sh,.taskcheck,.dockerignore,docs/ARCHITECTURE.md]
prio: 1
---
## Goal

Every later task has one fast check: lint, typecheck and tests, the API tests against a real,
disposable Postgres.

## Acceptance criteria
- [ ] npm workspaces `api/` and `web/`, Node 24 pinned (`.nvmrc`, `engines`), TypeScript strict,
      ESLint, Vitest with `@vitest/coverage-v8`; `package-lock.json` committed.
- [ ] `api`: a `shortlinks` CLI with `serve`, `migrate`, `seed` (stubs that exit non-zero with "not
      implemented" are fine except `serve`, which answers `/healthz`, on Fastify).
- [ ] API test setup starts a disposable Postgres 17 container (Docker) once per run and gives tests
      an empty database; one smoke test uses it.
- [ ] `scripts/check.sh` runs lint, `tsc --noEmit` and tests of both workspaces; `.taskcheck` calls
      it. It passes on a clean clone and takes < 2 min (time recorded in the evidence).
- [ ] `api/Dockerfile` (entrypoint `shortlinks`, default command `serve`, non-root) and
      `web/Dockerfile` (nginx serving the built files) build with `docker build`.
- [ ] `docs/ARCHITECTURE.md`: install (Linux/macOS), run, test, coverage command (where the report
      goes), env vars of `docs/testbed-spec.md` section 6.

## Notes
- Project `SPEC.md` "Stack" and "Layout".
