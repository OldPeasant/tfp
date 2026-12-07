---
title: Traces, metrics and JSON logs as specified
status: todo
owner:
deps: [tbb-api]
touches: [api/src,api/test]
prio: 1
---
## Goal

The API emits exactly the signals of `docs/testbed-spec.md` section 6, so one dashboard works for
both test bed projects.

## Acceptance criteria
- [ ] OTel traces over OTLP/HTTP with the resource attributes, span names and attributes of
      section 6; no export when `OTEL_EXPORTER_OTLP_ENDPOINT` is unset. A test with an in-memory
      exporter checks a resolve request produces the server span, `link.resolve` and db spans.
- [ ] `GET /metrics` with every metric of section 6 (names, types, labels, buckets, route
      templates, excluded paths); a test checks it.
- [ ] JSON logs (pino) on stdout with exactly the field names of section 6 (`ts`, `level` as a
      word, `msg`, ...), `trace_id`/`span_id` inside requests, no secrets; a test checks a request
      log line.
- [ ] `GET /version` returns `APP_VERSION`, `APP_COMMIT`, `APP_ENV`, `TESTBED_PROJECT`.
- [ ] `sh .taskcheck` passes.
