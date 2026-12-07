---
title: GitLab CI pipeline (thin)
status: todo
owner:
deps: [tba-scaffold]
touches: [.gitlab-ci.yml,scripts/ci]
prio: 2
---
## Goal

Every push to main is tested, built once into an image and scanned, with no logic in the YAML
(TFP 07: thin wrappers).

## Acceptance criteria
- [ ] `.gitlab-ci.yml` with stages test, build, scan; each job calls one script in `scripts/ci/`
      (`test.sh` runs `scripts/check.sh`, `build.sh`, `scan.sh`), nothing else.
- [ ] `build.sh` builds the image once and pushes it to the project's GitLab container registry
      tagged with the version of environments.md section 3 (12-character commit sha).
- [ ] `scan.sh` runs a dependency scan with Trivy (TFP D26, D29) and writes its JSON report as a
      job artifact (for TFP's `scan.py import` once `p1-dep-scan` lands).
- [ ] A pipeline on GitLab ran green for a commit of this task (link in the evidence). If the
      runner or registry isn't available to the project, hold with that note.
- [ ] Runtime versions in CI (Python, Postgres for tests) are the ones the check uses.
