---
title: Compose files for three environments
status: todo
owner:
deps: [tbb-api, tbb-web]
touches: [deploy,api/Dockerfile,web/Dockerfile]
prio: 2
---
## Goal

The app deploys to DEV/QA/PROD with docker compose the way `docs/testbed-environments.md` section 5
describes, driven by TFP's harness (`testbed/deploy b <env> <version>`).

## Acceptance criteria
- [ ] `deploy/compose.yaml` with `db` (Postgres 17, healthcheck, named volume), `migrate`, `seed`
      (`--if-empty`), `api`, `web` and the dependency order of environments.md section 5; `api`
      also on the external network `tfp-testbed-obs`.
- [ ] `deploy/dev.env`, `qa.env`, `prod.env` with the ports and settings of environments.md sections
      2 and 4, all faults off; the version only comes from the deploy (`APP_VERSION`).
- [ ] All three environments up at the same time as separate compose projects, isolated (own
      network, volume, ports): `curl localhost:818<1|2|3>/version` reports the version and env,
      `/r/seed-001` redirects, the frontend on `819<1|2|3>` lists links. Use TFP's `testbed/deploy`
      if it exists (`tb-harness`), otherwise the documented `docker compose` command, and say which.
- [ ] Redeploying the same version with `FAULT_ERROR_RATE=1` on QA makes `/r/seed-001` answer 500
      on QA only.
