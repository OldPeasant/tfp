---
title: GitHub Actions workflow (thin)
status: todo
owner:
deps: [tbb-scaffold]
touches: [.github/workflows,scripts/ci]
prio: 2
---
## Goal

Every push to main is tested, built once into images and scanned, with no logic in the workflow
(TFP 07: thin wrappers).

## Acceptance criteria
- [ ] `.github/workflows/ci.yml` with jobs test, build, scan; each step calls one script in
      `scripts/ci/` (`test.sh` runs `scripts/check.sh`, `build.sh`, `scan.sh`), nothing else.
- [ ] `build.sh` builds the `api` and `web` images once and pushes them to GHCR, tagged with the
      version of environments.md section 3 (12-character commit sha).
- [ ] `scan.sh` runs a dependency scan with Trivy (TFP D26, D29) and uploads its JSON report as a
      workflow artifact (for TFP's `scan.py import` once `p1-dep-scan` lands).
- [ ] A workflow run on GitHub went green for a commit of this task (link in the evidence). If
      Actions or GHCR isn't available to the project, hold with that note.
- [ ] Runtime versions in CI (Node, Postgres for tests) are the ones the check uses.
