---
title: Work item kinds
status: done
owner: dell26/agent-1
deps: [chore-tier,p1-board-branch]
touches: [tasks.py,board.py,dashboard,templates/kinds,tests/test_kinds.py]
prio: 2
lease_until: 
---
## Goal

Every item has a `kind` that drives ranking, display and later gates.

## Acceptance criteria
- [x] `kind:` front matter with the phase 1 kinds. `new --kind <k>`; `--chore` stays as an alias.
      Unknown kinds are refused, and a missing kind means `feature`.
  - verified (2026-12-08 08:40+0100 by dell26/agent-1): python3 -I tests/test_kinds.py -> 24 OK: new --kind writes kind: + template for all 7 D29 kinds, --chore alias (and --chore --kind bug refused), unknown kinds (release, epic, Bug) refused with no file written, missing/empty kind: reads as feature; check reports an unknown kind in a file; dashboard/test_dashboard.py -> 14 OK incl. editor refusing kind: epic
- [~] `list`, `status`, `BOARD.md` and the dashboard show the kind and can filter by it.
  - skipped (2026-12-08 08:40+0100 by dell26/agent-1): CLI part verified: python3 -I tests/test_kinds.py -> OK (list/status/graph --kind filter and show kind; BOARD.md Kind column; board.html kind label), python tasks.py list --kind chore / status --kind feature on this board -> filtered output; dashboard/test_dashboard.py -> /api/state sends kind. Dashboard UI (kind select filter, card tag, drawer row) built with npm run build (bundle contains the filter) but NOT run in a browser: the sandbox refused starting dashboard/server.py and there is no Angular/browser test setup
- [x] Templates per kind (e.g. `investigation` requires a written finding with evidence, `incident`
      requires follow-up items) as starting criteria for `new`.
  - verified (2026-12-08 08:40+0100 by dell26/agent-1): python3 -I tests/test_kinds.py -> OK: test_every_kind_has_a_template_with_criteria (new --kind <k> body = templates/kinds/<k>.md for all 7 kinds), investigation template requires a written finding with evidence, incident template requires follow-up items; project templates/kinds override TFP's; fallback to the empty skeleton without templates

## Notes

- D29 (kinds, no `release` before phase 3; missing kind = `feature`). Builds on `kind: chore` from `chore-tier`.
- Design: `docs/next-level/boards/phase-1-continuous-board.md` and `docs/next-level/decisions.md` on branch `next-level`.
- ASSUMPTION (2026-12-08 08:29+0100 by dell26/agent-1): Kind templates live in templates/kinds/<kind>.md; new looks first in the project's own templates/kinds, then next to tasks.py, else uses the old empty skeleton. Projects that copy only tasks.py get the skeleton until they copy templates/kinds too (SETUP.md not changed here, p1-board-docs/p1-living-spec can add it).
- ASSUMPTION (2026-12-08 08:29+0100 by dell26/agent-1): new writes no kind: line for a feature (the default), so files look as before and existing tooling/tests that expect no kind: keep working; the Kind column is appended last in list and BOARD.md so scripts parsing the old columns don't break.
- ASSUMPTION (2026-12-08 08:29+0100 by dell26/agent-1): graph --kind filters BOARD.md only; board.html (static, written by the same command) always shows the whole board with a kind label on non-feature tasks. The interactive dashboard app filters with a kind selector. An unknown kind in a task file is reported by check (and so refused by dashboard edits through taskedit).
- ASSUMPTION (2026-12-08 08:40+0100 by dell26/agent-1): Dashboard kind filter/tag/drawer row (dashboard/web board.ts, drawer.ts) were built but not exercised in a browser here; a human should open python dashboard/server.py once and try the 'All kinds' selector.
- done by dell26/agent-1: `for f in tests/test_agent_settings.py tests/test_board_branch.py tests/test_skip_touches.py tests/test_sync_merge.py tests/test_assumptions.py tests/test_done_gate.py tests/test_wip_backup.py tests/test_quality_gate.py tests/test_overbudget.py tests/test_chores.py tests/test_extras.py tests/test_chore_runner.py tests/test_board_limits.py tests/test_kinds.py; do python3 -I "$f" >/dev/null 2>&1 || { echo "FAIL $f"; python3 -I "$f" 2>&1 | tail -30; exit 1; }; done; bash tests/test_publish.sh >/dev/null 2>&1 || { echo "FAIL tests/test_publish.sh"; exit 1; }` passed in 302s on 5657b7f11; criteria verified 2/3, skipped #2
