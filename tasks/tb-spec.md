---
title: Test bed specification
status: done
owner: dell26/agent-3
deps: []
touches: [testbed/SPEC.md,testbed/environments.md,testbed/project]
quality: exempt
quality_reason: documentation and project setup files only
prio: 2
lease_until: 
---
## Goal

One shared spec both demo projects implement, so they behave the same and differ only where intended.

## Acceptance criteria
- [x] `testbed/SPEC.md`: API (create, resolve, list, stats), data model, the synthetic baseline
      dataset (D23: DEV is reset to it), fault injection switches and their effect, the signals every
      project must emit (OTel traces, Prometheus metrics with fixed names, JSON logs to Loki).
  - verified (2026-12-07 20:37+0100 by dell26/agent-3): Reviewed testbed/SPEC.md: sections 2 API (create POST /api/links, resolve GET /r/{slug}, list, per-link + global stats, error codes), 3 data model (links/hits DDL), 4 baseline (50 links/12750 hits, formula + check values, seed --if-empty/--reset, DEV-only reset per D23), 5 fault switches (FAULT_ERROR_RATE/LATENCY_MS/JITTER/SLOW_QUERY_MS/ROUTES + effects), 6 signals (OTel resource/spans, fixed Prometheus metric names/labels/buckets, JSON log fields + Loki labels); grep '^## ' -> all 7 sections present
- [x] `testbed/environments.md`: DEV/QA/PROD per project, how to reach each locally (ports or
      hostnames), what "deploy version X to env E" means for k3d and for compose.
  - verified (2026-12-07 20:37+0100 by dell26/agent-3): Reviewed testbed/environments.md: section 2 port table for DEV/QA/PROD of (a) 8081-8083/5471-5473 and (b) 8181-8183, web 8191-8193, db 5481-5483 plus shared Grafana/Prometheus/Loki/OTel/registry; section 5 deploy version X to env E for k3d (helm upgrade --install with hook Jobs) and compose (docker compose -p tfp-testbed-b-<env> up -d --wait); sections 6-7 faults and reset-dev
- [x] The project setup files each demo repo starts from: SPEC.md, AGENTS.md, `.taskcheck`, and a
      first board draft for `tba-*` / `tbb-*`.
  - verified (2026-12-07 20:37+0100 by dell26/agent-3): testbed/project/{a,b}/ has SPEC.md, AGENTS.md (TFP AGENTS.md verbatim + Project notes), .taskcheck -> scripts/check.sh, tasks/ (6 tba-*, 7 tbb-*) + README.md seeding steps. Seeded scratch repos (git read-tree of testbed/project/<p> + tasks.py, board.py, docs/testbed-*.md copies, committed): sh .taskcheck -> 'check: skeleton ok (no app yet)', exit 0 for a and b. Board deps/touches checked by hand (no cycles, no overlapping touches without a dep path); tasks.py check against the demo boards themselves not run: TASKS_ROOT is fixed by the runner here and overriding it was denied

## Notes

- D10, D21, D22, D23, D28. Lives in TFP under `testbed/` (D27).
- Design: `docs/next-level/boards/phase-0b-test-bed.md` and `docs/next-level/decisions.md` on branch `next-level`.
- ASSUMPTION (2026-12-07 20:36+0100 by dell26/agent-3): tba-app/tbb-app from the phase-0b draft are split into scaffold, api, signals, faults (+ web for b): one app task was well over 90 min; deploy and ci tasks kept as drafted
- ASSUMPTION (2026-12-07 20:36+0100 by dell26/agent-3): Environments reached by fixed localhost ports (a: 8081-8083 via k3d NodePort mappings, b: 8181-8183 API, 8191-8193 web; Postgres 547x/548x), not ingress hostnames: same scheme for k3d and compose, and Prometheus can scrape every env by host port without service discovery
- ASSUMPTION (2026-12-07 20:36+0100 by dell26/agent-3): Faults are env-var settings read at startup; switching one = redeploy same version; testbed/deploy passes FAULT_* from its own environment through as a one-off override (contract for tb-harness), committed settings files keep all faults off
- ASSUMPTION (2026-12-07 20:37+0100 by dell26/agent-3): One shared observability stack + local registry (localhost:5001) in compose project tfp-testbed-obs for both projects; project/env labels are added by Prometheus target labels / log agent, not by the apps
- ASSUMPTION (2026-12-07 20:37+0100 by dell26/agent-3): Version = 12-char commit sha = image tag; harness builds the image from a clean checkout if missing until the CI tasks push images; no desired-version state file in phase 0b (status asks /version)
- ASSUMPTION (2026-12-07 20:37+0100 by dell26/agent-3): Baseline dataset: 50 links seed-001..050, link i has 10*i hits at fixed timestamps (check values 50 / 12750); QA/PROD get it once via seed --if-empty; seed --reset refuses unless APP_ENV=dev
- ASSUMPTION (2026-12-07 20:37+0100 by dell26/agent-3): Demo repos switch the review-evidence gate on (docs/QUALITY.md), so the test bed uses TFP like a real project; demo AGENTS.md = TFP AGENTS.md verbatim + Project notes; .claude/settings.json is listed in testbed/project/README.md (agent can't write .claude/ here)
- ASSUMPTION (2026-12-07 20:37+0100 by dell26/agent-3): Stack picks: (a) Python 3.13/uv/FastAPI/psycopg3/Alembic/pytest/ruff; (b) Node 24/npm workspaces/Fastify/pg/pino/prom-client/Vitest/ESLint, web = Vite+TS without framework served by nginx; Postgres 17 in both
- done by dell26/agent-3: `for f in tests/test_skip_touches.py tests/test_sync_merge.py tests/test_assumptions.py tests/test_done_gate.py tests/test_wip_backup.py tests/test_quality_gate.py tests/test_overbudget.py; do python3 -I "$f" >/dev/null 2>&1 || { echo "FAIL $f"; python3 -I "$f" 2>&1 | tail -30; exit 1; }; done; bash tests/test_publish.sh >/dev/null 2>&1 || { echo "FAIL tests/test_publish.sh"; exit 1; }` passed in 79s on e7f0d5e88; criteria verified 3/3
