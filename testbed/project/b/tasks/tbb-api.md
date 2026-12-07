---
title: Short-links API, migrations and baseline seed
status: todo
owner:
deps: [tbb-scaffold]
touches: [api/src,api/migrations,api/test]
prio: 1
---
## Goal

The service as specified in `docs/testbed-spec.md` sections 2-4, with tests.

## Acceptance criteria
- [ ] SQL migration creating `links` and `hits` exactly as in section 3; `shortlinks migrate`
      applies it.
- [ ] Every endpoint, rule and error code of section 2 including CORS, with API tests for each
      (paging limits, reserved `seed-` slugs, unknown path 404, wrong method 405, resolve records a
      hit in one transaction).
- [ ] `shortlinks seed --if-empty` and `--reset` as in section 4; a test checks the check values
      (50 links, 12750 hits, `top`) and that `--reset` exits 2 unless `APP_ENV=dev`.
- [ ] `sh .taskcheck` passes.

## Notes
- Signals (section 6) and faults (section 5) are `tbb-signals` and `tbb-faults`; leave hooks, don't
  implement them here.
