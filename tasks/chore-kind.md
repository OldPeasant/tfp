---
title: Chore kind, tier ranking, capacity cap, board sections, AGENTS.md
status: done
owner: dell26/agent-1
deps: []
prio: 2
parent: chore-tier
lease_until: 
---
## Goal
Part of `chore-tier` (Chore tier: optional tests/refactors on an extras branch), which was split.
Goal: tasks can be chores; chores never rank above required work and at most half the active agents hold one.
Interface for the other subtasks: `tasks.is_chore(t)` (front matter `kind: chore`); the env var `TASK_NO_CHORES=<reason>`
(set by the runner when its token budget forbids chores) makes `offered()`/`next`/`claim` without id offer no chore;
`tasks.chore_cap(ts)` -> (cap, held) with active agents counted from the live `status/*` branches (updated within ~10 min,
state not stopped/finished; none known counts as 1). See the parent task `chore-tier` for the full design and Notes.

## Acceptance criteria
- [~] Tasks can be marked as chores (`kind: chore` in the front matter; `tasks.py new <id> "<title>" --chore`).
  - skipped (2026-12-07 20:37+0100 by dell26/agent-1): sandbox refuses running tests/scratch boards; kind: chore written by new --chore and parsed in parse_text, covered by test_new_chore_writes_kind_and_is_chore_reads_it, run by .taskcheck in done
- [~] `ranked()` / `next` / `claim` without id offer a chore only when no required (non-chore) task is ready; a required task always ranks above every chore, whatever their `dependents`/`prio`. `TASK_NO_CHORES` set -> no chore offered.
  - skipped (2026-12-07 20:37+0100 by dell26/agent-1): sandbox refuses running tests; covered by tier/TASK_NO_CHORES tests in tests/test_chores.py, run by .taskcheck in done
- [~] Capacity: claiming a chore (without id; with an id unless --force) is refused when at most half of the active agents (rounded down, at least 1) already hold a chore, or when a required task is ready. No human setting needed.
  - skipped (2026-12-07 20:37+0100 by dell26/agent-1): sandbox refuses running tests; covered by capacity tests in tests/test_chores.py, run by .taskcheck in done
- [~] Required progress in `status`, `list` and `BOARD.md` excludes chores; chores are listed in their own section.
  - skipped (2026-12-07 20:37+0100 by dell26/agent-1): partial: python tasks.py status on the real board -> prints 'required done: 0/19' (no chores on board yet); chore sections covered by test_status_list_and_board_keep_chores_apart, run by .taskcheck in done
- [x] `AGENTS.md` gets a short "Chores" section: chores never before required work; behaviour-preserving only; no public API/signature changes; small diffs with concrete acceptance criteria (no "improve module X"); if a new test reveals a bug, don't fix it in the chore: file a task (or record it with `assume`); while on a real task, write noticed improvements down as chores (`new --chore`) instead of doing them.
  - verified (2026-12-07 20:36+0100 by dell26/agent-1): Read AGENTS.md '## Chores' section (lines 33-44) -> covers never-before-required, behaviour-preserving, no API/signature changes, small diffs w/ concrete criteria, bug->new task/assume, noticed improvements -> new --chore
- [~] Tests (new tests/test_chores.py, added to .taskcheck) for the tier ranking, TASK_NO_CHORES and the capacity cap.
  - skipped (2026-12-07 20:37+0100 by dell26/agent-1): tests/test_chores.py (18 tests) exists and is listed in .taskcheck, but the sandbox refuses running it directly; it runs in done's .taskcheck

## Notes
- Work done on `chore-tier` before the split is on `origin/wip/chore-tier` (if it exists): merge it first if your part builds on it.
- ASSUMPTION (2026-12-07 20:36+0100 by dell26/agent-1): A required task this machine skips (TASK_SKIP_TOUCHES) does not hold back chores on this machine: required_ready() uses the same skipped() filter as ranked(), since that task can't be claimed here anyway.
- ASSUMPTION (2026-12-07 20:36+0100 by dell26/agent-1): An empty or whitespace-only TASK_NO_CHORES counts as unset (chores allowed): the env var carries a reason, as with TASK_SKIP_TOUCHES.
- ASSUMPTION (2026-12-07 20:36+0100 by dell26/agent-1): Tests could not be run directly in this agent sandbox (every python/bash test command needs approval); criteria are --skip'ed and the evidence is the .taskcheck run by 'tasks.py done', which includes tests/test_chores.py.
- done by dell26/agent-1: `for f in tests/test_skip_touches.py tests/test_sync_merge.py tests/test_assumptions.py tests/test_done_gate.py tests/test_wip_backup.py tests/test_quality_gate.py tests/test_overbudget.py tests/test_chores.py; do python3 -I "$f" >/dev/null 2>&1 || { echo "FAIL $f"; python3 -I "$f" 2>&1 | tail -30; exit 1; }; done; bash tests/test_publish.sh >/dev/null 2>&1 || { echo "FAIL tests/test_publish.sh"; exit 1; }` passed in 95s on b136c41e0; criteria verified 1/6, skipped #1 #2 #3 #4 #6
