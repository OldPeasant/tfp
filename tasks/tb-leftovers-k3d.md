---
title: testbed: leftovers() fails cleanly when 'k3d cluster list' fails or prints non-JSON
status: todo
owner:
deps: [tb-harness, tb-harness-hardening]
touches: [testbed/bin,tests/test_testbed_harness.py]
prio: 2
---
## Goal

`leftovers()` in `testbed/bin/testbed` lists k3d clusters with `check=False` and `or "[]"`, so a failing
`k3d cluster list` counts as "no cluster left" (and `down` reports success), and non-JSON output raises a
raw JSONDecodeError. Make it fail like the container listings (tb-harness TW-1 / CR-3). Split out of
tb-harness-k3d (held: needs a machine with Docker Engine + k3d); this part can be done and tested with a
fake `k3d` on PATH, no real k3d needed.

## Acceptance criteria
- [ ] When `k3d` is on PATH and `k3d cluster list -o json` exits non-zero, `leftovers()` (and `down`)
      raise `Fail("cannot check for leftovers: ...")` instead of reporting nothing left; test with a fake `k3d`.
- [ ] Non-JSON output from `k3d cluster list -o json` raises `Fail` with a clear message, not JSONDecodeError; test covers it.
- [ ] Existing leftovers/down tests still pass (`python -m unittest tests.test_testbed_harness`).

## Notes

- Reuse the `listing()` helper inside `leftovers()`.
