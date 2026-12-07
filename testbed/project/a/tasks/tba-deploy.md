---
title: Helm chart, three environments on k3d
status: todo
owner:
deps: [tba-api]
touches: [deploy/helm,Dockerfile]
prio: 2
---
## Goal

The app deploys to DEV/QA/PROD on k3d the way `docs/testbed-environments.md` section 5 describes,
driven by TFP's harness (`testbed/deploy a <env> <version>`).

## Acceptance criteria
- [ ] `deploy/helm/shortlinks`: Deployment (1 replica, readiness `/readyz`, liveness `/healthz`),
      NodePort Service, Postgres StatefulSet with PVC, migrate pre-install/pre-upgrade hook Job,
      `seed --if-empty` post-install/post-upgrade hook Job. `helm lint` passes.
- [ ] `deploy/helm/values-dev.yaml`, `-qa`, `-prod` with the ports and settings of
      environments.md sections 2 and 4, all faults off; `image.tag` set only by the deploy.
- [ ] Deployed to all three namespaces of a k3d cluster created as environments.md describes, with
      the image built from this repo: `curl localhost:808<1|2|3>/version` reports the version and
      env, `/r/seed-001` redirects. Use TFP's `testbed/deploy` if it exists (`tb-harness`),
      otherwise the documented `helm upgrade --install` command, and say which.
- [ ] Redeploying the same version with `FAULT_ERROR_RATE=1` on QA makes `/r/seed-001` answer 500
      on QA only.

## Notes
- Needs Docker, k3d, Helm, kubectl on the machine. `.taskcheck` stays fast: `helm lint` may go into
  it, the k3d deploy doesn't.
