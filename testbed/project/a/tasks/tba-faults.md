---
title: Fault injection switches
status: todo
owner:
deps: [tba-signals]
touches: [src/shortlinks,tests]
prio: 1
---
## Goal

Faults can be switched on per environment, so later TFP phases (watch periods, rollback, ops loop)
have something to find.

## Acceptance criteria
- [ ] `FAULT_ERROR_RATE`, `FAULT_LATENCY_MS`, `FAULT_LATENCY_JITTER_MS`, `FAULT_SLOW_QUERY_MS`,
      `FAULT_ROUTES` with exactly the effects of `docs/testbed-spec.md` section 5; invalid values
      stop startup with exit code 1.
- [ ] `shortlinks_faults_active`, `shortlinks_faults_injected_total`, the span attribute
      `testbed.fault` and the log field `fault` as specified.
- [ ] Tests per switch (section 7): error rate 1 -> 500 + counter; latency; slow query visible in
      `shortlinks_db_query_duration_seconds{query="resolve"}`; `FAULT_ROUTES=resolve` leaves the API
      alone; health/metrics never affected.
- [ ] `sh .taskcheck` passes.
