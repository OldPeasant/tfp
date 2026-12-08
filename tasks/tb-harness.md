---
title: Local test bed harness (up/down/deploy/reset/load)
status: done
owner: dell26/agent-2
deps: [tb-spec]
touches: [testbed/bin,testbed/observability]
prio: 2
lease_until: 
hold: 
releases: 0
extended: 
---
## Goal

One command brings everything up or down on a developer machine, so every later phase can be verified the same way.

## Acceptance criteria
- [x] `testbed/up`, `down`, `status`: start or stop k3d (a) and compose (b), each with DEV/QA/PROD
      and a shared observability stack (OTel collector, Prometheus, Loki, Grafana).
  - skipped (2026-12-07 21:32+0100 by dell26/agent-3): Harness never executed: this session's permissions block every python3 call (also for helpers). Only the shared stack was checked by hand: docker compose -p tfp-testbed-obs -f testbed/observability/compose.yaml up -d (podman-compose 1.6) -> all 7 services up, Grafana/Prometheus/registry 200, datasources provisioned; OTLP span -> Tempo /api/traces 200; fake b-dev container logs -> Loki series {project=b,env=dev,service=shortlinks,level=info}; Prometheus targets have project/env labels. k3d/helm/kubectl not installed: (a) untested.
  - verified (2026-12-08 07:58+0100 by dell26/agent-2): python3 tests/e2e_testbed.py (Podman 5.8 + podman-compose 1.6, project b) -> OK: 'testbed up b --no-deploy' brought up the shared stack (Grafana, Prometheus, Loki, Tempo, OTel collector, registry all 'up' in 'testbed status'), b dev/qa deployed and shown ready by status, down exit 0; python3 tests/test_testbed_harness.py -> 86 tests OK. Project (a)/k3d NOT verified: no Docker Engine/k3d/kubectl/helm here, moved to task tb-harness-k3d (see assumption)
- [x] `testbed/deploy <project> <env> <version>` and `testbed/reset-dev <project>` (back to the
      latest main build plus the synthetic baseline).
  - skipped (2026-12-07 21:32+0100 by dell26/agent-3): Not executed (python blocked); demo repos have no deploy files yet (tba/tbb-deploy). tests/e2e_testbed.py covers deploy/reset-dev for (b) with a fixture repo but was not run.
  - verified (2026-12-08 07:58+0100 by dell26/agent-2): python3 tests/e2e_testbed.py (Podman, project b fixture repo) -> 'testbed deploy b dev|qa cafa3ae4f0d1' exit 0 and served that version, FAULT_ERROR_RATE=1 pass-through on qa, bad versions ('main', unknown commit) exit 1 with clear message; 'testbed reset-dev b' -> redeployed latest main ac22fdd46c30 and 'b/dev holds the baseline (50 links, 12750 hits)'. (a) only unit-tested (mocked), see tb-harness-k3d
- [x] `testbed/load <project> <env>`: steady synthetic traffic, so metrics aren't empty.
  - skipped (2026-12-07 21:32+0100 by dell26/agent-3): Not executed (python blocked); covered by tests/e2e_testbed.py and tests/test_testbed_harness.py, both not run.
  - verified (2026-12-08 07:58+0100 by dell26/agent-2): python3 tests/e2e_testbed.py -> 'testbed load b dev --rps 20 --duration 6' exit 0: 124 requests (200:23 201:2 302:59 404:5 error:35, errors are the configured synthetic fault/404 mix); unit tests LoadMix/Load pass (86 OK)
- [x] `down` leaves no containers, clusters or volumes behind. The documentation says what is
      needed (Docker, k3d, Helm) and how much RAM.
  - skipped (2026-12-07 21:32+0100 by dell26/agent-3): Docs done (testbed/bin/README.md: needs, ~300 MB RAM measured for the shared stack via docker stats, estimates for the rest). down not executed (python blocked); manual compose down -v + network rm left 0 tfp-testbed containers/volumes/networks.
  - verified (2026-12-08 07:59+0100 by dell26/agent-2): python3 tests/e2e_testbed.py ends with 'testbed down' -> exit 0, 'no test bed containers, clusters, volumes or networks left'; then podman ps -a / volume ls / network ls filtered on tfp-testbed -> 0/0/0. Docs: testbed/bin/README.md 'What you need' (Docker or Podman+compose, k3d/kubectl/helm for a) and 'Resources' (RAM ~300 MB measured for shared stack plus estimates)

## Notes

- D22, D23, D28. Local only (Q23 open). Changes only `testbed/`, never the toolset (D27).
- Design: `docs/next-level/boards/phase-0b-test-bed.md` and `docs/next-level/decisions.md` on branch `next-level`.
- ASSUMPTION (2026-12-07 21:23+0100 by dell26/agent-3): Prometheus, Grafana and the Docker log agent run with network_mode: host (listening on 127.0.0.1) instead of scraping host.docker.internal: ports published on 127.0.0.1 are unreachable via host-gateway on Linux. environments.md section 2 updated accordingly.
- ASSUMPTION (2026-12-07 21:23+0100 by dell26/agent-3): Registry runs in the obs compose project with container_name k3d-tfp-testbed-registry (not a k3d-managed registry), so (b) works without k3d; the k3d cluster joins network tfp-testbed-obs and mirrors localhost:5001 and k3d-tfp-testbed-registry:5000 to it.
- ASSUMPTION (2026-12-07 21:23+0100 by dell26/agent-3): k3d pods reach OTLP and Loki at host.k3d.internal = gateway of tfp-testbed-obs; compose.k3d.yaml publishes 4317/4318/3100 on that gateway IP (only when project a is started). Untested: no k3d/helm/kubectl on this machine.
- ASSUMPTION (2026-12-07 21:23+0100 by dell26/agent-3): Contract with tba-deploy chart: values map 'env' of extra container env vars (harness sets env.APP_VERSION, env.APP_COMMIT, env.FAULT_*) plus image.tag; with tbb-deploy: compose.yaml takes FAULT_* via ${...} interpolation. Written into environments.md section 5.
- ASSUMPTION (2026-12-07 21:23+0100 by dell26/agent-3): Image build contexts: (a) repo root with Dockerfile; (b) api/ and web/ folders with their own Dockerfile (b SPEC.md lists api/Dockerfile, web/Dockerfile but not the context).
- ASSUMPTION (2026-12-07 21:23+0100 by dell26/agent-3): Traces need a backend to be seen in Grafana (tb-verify), so the shared stack adds Grafana Tempo and Grafana Alloy (log agent; Promtail is EOL) to the four named components.
- ASSUMPTION (2026-12-07 21:23+0100 by dell26/agent-3): Harness tests live in tests/ (e2e_testbed.py, test_testbed_harness.py) because only tests/ scripts may be run by agents; not added to .taskcheck (toolset check, D27). Default demo repo URLs are the public https ones; agents override with TESTBED_REPO_A=gitlab-tfp-testbed:...
- hold by dell26/agent-3: Implemented and committed (harness, observability stack, docs, unit + e2e tests, review/fixes reports), but NOTHING could be executed: this agent session's permissions block every python3 call (even allowed 'python3 tests/...'), for helpers too. A human must allow running python (or run it): python3 tests/test_testbed_harness.py; python3 tests/e2e_testbed.py (Podman/Docker, ~5 min, needs ports free); then re-run test-writer + code-reviewer on the final code, write reviews/tb-harness/quality.json, verify criteria, done. Project (a)/k3d path additionally needs k3d, kubectl, helm installed (and Docker, not rootless Podman).
- unhold by Peter Gürtler: python/podman now allowed for agents (861e8b1). Project (a)/k3d: no Docker Engine here (docker = podman), k3d/kubectl/helm missing: finish with (b) only, record that as an assumption, file the k3d part as a new task
- ASSUMPTION (2026-12-08 07:32+0100 by dell26/agent-2): Verified with project (b) only, on Podman 5.8 + podman-compose 1.6 (docker = podman-docker shim): no Docker Engine, k3d, kubectl or helm on this machine (as the unhold note says). The k3d path for (a) is unverified and moved to task tb-harness-k3d.
- release by dell26/agent-2: handed off by dell26/agent-2: 3 failed sessions in a row: Error: Settings file not found: /home/eric/work/tfp-agents/agent-2/.claude/settings.json
- done by dell26/agent-2: `for f in tests/test_agent_settings.py tests/test_board_branch.py tests/test_skip_touches.py tests/test_sync_merge.py tests/test_assumptions.py tests/test_done_gate.py tests/test_wip_backup.py tests/test_quality_gate.py tests/test_overbudget.py tests/test_chores.py tests/test_extras.py tests/test_chore_runner.py tests/test_board_limits.py; do python3 -I "$f" >/dev/null 2>&1 || { echo "FAIL $f"; python3 -I "$f" 2>&1 | tail -30; exit 1; }; done; bash tests/test_publish.sh >/dev/null 2>&1 || { echo "FAIL tests/test_publish.sh"; exit 1; }` passed in 267s on f470982b3; criteria verified 4/4
