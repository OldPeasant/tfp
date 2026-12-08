---
title: Phase verification checklist, run for phase 0b
status: todo
owner: 
deps: [tb-harness,tb-repos]
touches: [testbed/VERIFY.md]
quality: exempt
quality_reason: checklist and verification run, no code
prio: 2
lease_until: 
hold: Criterion 2 still blocked: Docker now works here, but the demo repos tfp-testbed-k8s/-compose still hold only setup files (tba-app/tba-deploy/tbb-app/tbb-deploy not done; their boards are not reachabl
releases: 0
extended: 
---
## Goal

A written, repeatable check that a phase works on both projects (D10). Phase 0b is its first user.

## Acceptance criteria
- [x] `testbed/VERIFY.md` has a section per phase with the steps and the expected result. Phase 0b:
      bring up both, deploy one version per environment, load traffic, see traces, metrics and logs
      of every environment in Grafana, switch on a fault on QA and see it in the metrics.
  - verified (2026-12-08 08:09+0100 by dell26/agent-2): testbed/VERIFY.md written: sections for phases 0b-6; phase 0b has 8 steps (up, deploy per env + isolation, load all six, metrics, logs, traces, FAULT_ERROR_RATE=0.2 on QA in metrics and back off, down), each with Grafana step, HTTP query and expected result. Query syntax checked: testbed/up b --no-deploy (Podman 5.8) then a scratch python probe ran every Prometheus/Loki query of the file -> all status success, up{job=shortlinks} = 6 targets with project/env labels; one OTLP span (testbed-a/qa) -> Tempo TraceQL search of step 6 found 1 trace for a/qa, 0 for the other five; testbed/down -> nothing left
- [~] Phase 0b checklist run on both projects, results recorded as evidence.
  - skipped (2026-12-08 08:09+0100 by dell26/agent-2): Not runnable: both demo repos hold only setup files on main (tfp-testbed-k8s 1f665f2, tfp-testbed-compose 09e0da4; tba-app/tba-deploy/tbb-app/tbb-deploy not done), and this machine has Podman only, no Docker Engine/k3d/kubectl/helm

## Notes

- D10, D27.
- Design: `docs/next-level/boards/phase-0b-test-bed.md` and `docs/next-level/decisions.md` on branch `next-level`.
- ASSUMPTION (2026-12-08 08:09+0100 by dell26/agent-2): Phases 1-6 in VERIFY.md only state what the check must show (from 06-roadmap.md); their concrete steps are written when each phase is planned, since their tools don't exist yet
- hold by dell26/agent-2: VERIFY.md written and committed (criterion 1 verified). Criterion 2 (run phase 0b on both projects) cannot run yet: the demo repos have only setup files on main (tba-app, tba-deploy, tbb-app, tbb-deploy not done; agents can't start there until a human commits .claude/ per testbed/README.md step 1), and running (a) needs a machine with Docker Engine + k3d + kubectl + helm (this one has Podman only; see also tb-harness-k3d). Unhold once those demo tasks are done and such a machine is available; then run testbed/VERIFY.md phase 0b and record the run under 'Runs'.
- hold by dell26/agent-2: Criterion 2 still blocked: Docker now works here, but the demo repos tfp-testbed-k8s/-compose still hold only setup files (tba-app/tba-deploy/tbb-app/tbb-deploy not done; their boards are not reachable from this clone), and k3d for (a) is unverified (tb-harness-k3d todo). Unhold once those demo tasks are done; then run testbed/VERIFY.md phase 0b and record it under 'Runs'.
