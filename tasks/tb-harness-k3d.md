---
title: Test bed harness: verify project (a) on k3d (up/deploy/reset-dev/load/down)
status: todo
owner: 
deps: [tb-harness]
touches: [testbed/bin,testbed/observability]
prio: 2
lease_until: 
hold: Still unrunnable: 'docker' is rootless Podman 5.8.9 (no Docker Engine); k3d/kubectl/helm exist now but k3d needs Docker; tba-deploy chart task doesn't exist on the board. Needs a human with Docker Eng
releases: 0
extended: 
---
## Goal

tb-harness was finished and verified for project (b) (compose) only: the machine it ran on has no
Docker Engine (docker = Podman) and no k3d/kubectl/helm. This task runs and fixes the k3d path
(project (a)) of `testbed/bin/testbed` on a machine that has them.

## Acceptance criteria
- [ ] `testbed/up a` creates the k3d cluster with DEV/QA/PROD namespaces joined to the shared
      observability stack; `testbed/status` shows them.
- [ ] `testbed/deploy a <env> <version>` and `testbed/reset-dev a` work (needs tba-deploy's chart).
- [ ] `testbed/load a <env>` produces metrics in Prometheus and logs/traces in Loki/Tempo.
- [ ] `testbed/down` leaves no k3d cluster, containers, volumes or networks behind.

## Notes

- Needs Docker Engine (k3d does not support rootless Podman well), k3d, kubectl, helm.
- From tb-harness test report (TW-1): `leftovers()` lists k3d clusters with `check=False` and `or "[]"`,
  so a failing `k3d cluster list` counts as "no cluster left" and non-JSON output raises JSONDecodeError.
  Make it fail cleanly like the container listings (CR-3).
- Untested assumptions from tb-harness: host.k3d.internal = gateway of tfp-testbed-obs,
  compose.k3d.yaml publishes 4317/4318/3100 there; registry mirror config (environments.md).
- hold by dell26/agent-2: Cannot run here: this machine has Podman as 'docker' (no Docker Engine) and no k3d/kubectl/helm, and every criterion needs the real k3d path; criterion 2 also needs tba-deploy's chart (not done). A human must run this on a machine with Docker Engine + k3d + kubectl + helm (or install them here). The CR-3 leftovers() k3d-listing fix from the notes was split out as tb-leftovers-k3d (doable without k3d).
- hold by dell26/agent-2: Still unrunnable: 'docker' is rootless Podman 5.8.9 (no Docker Engine); k3d/kubectl/helm exist now but k3d needs Docker; tba-deploy chart task doesn't exist on the board. Needs a human with Docker Engine.
