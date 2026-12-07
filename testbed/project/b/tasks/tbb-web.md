---
title: Static frontend (list, create, stats)
status: todo
owner:
deps: [tbb-scaffold]
touches: [web]
prio: 2
---
## Goal

The static frontend of `docs/testbed-spec.md` section 2 "Frontend", served separately from the API.

## Acceptance criteria
- [ ] Three views on Vite + TypeScript without a UI framework: list (paged, 20 per page), create
      (form; shows the new short link or the API's error message), stats of one link (total, last
      hit, 7-day bars). Visual direction with the `frontend-design` skill; nothing beyond these views.
- [ ] `API_BASE_URL` is read at runtime from `/config.js`, written by the `web` container at start
      from its environment, so one image serves every environment.
- [ ] Unit tests (Vitest) for the API client and the view logic (paging, error display); in
      `.taskcheck`.
- [ ] Checked in a browser against a locally running API (`shortlinks serve` + Postgres with the
      baseline): list shows `seed-*` links, creating a link works, stats show bars. Say how it was
      checked (screenshot path or the tool used).
