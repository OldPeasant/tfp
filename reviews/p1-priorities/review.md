# Code Review

Date: 2026-12-08

Task: p1-priorities - Ranking across kinds

Scope: `git diff 19d8a0b..HEAD` (task commits 7023f5e, 874d11f, 86534ef, 76a4bbd; the other commits in the range are board heartbeat/assume/verify commits for other tasks). Committed changes only. This is the second review, of the final revision after the fixer (reviews/p1-priorities/fixes.md).

Requirements:
- Task p1-priorities acceptance criteria and recorded assumptions (`python tasks.py show p1-priorities`)
- Design: `origin/next-level:docs/next-level/boards/phase-1-continuous-board.md`, "Decided (D29)" items 1 and 2 and the p1-priorities section
- AGENTS.md (protocol, chores); existing chore-tier and model-picking behaviour in tasks.py and agents.py
- First review (CR-1) and test report (TW-1) of this task

Git range:
- Branch: main
- HEAD: 76a4bbd329b841ec5eaf7545981e4e345e916aeb
- Base/start: 19d8a0bfc4df80c84499bf8e0112805458b092b6
- Commits reviewed: 4 task commits (plus board-only commits in the range, not code)

Summary: 0 P0, 0 P1, 0 P2, 0 P3

## P0 Critical

None.

## P1 High

None.

## P2 Medium

None.

## P3 Low

None.

## Review notes (no finding)

- CR-1 from the first review is resolved. `agents.py:851` now builds `required` from non-chore tasks with
  `tasks.offerable(t)`, so an open proposal no longer counts for `required_open`. That means it does not keep
  the runner alive, does not apply the `RESERVE_OPEN` chore reserve, and does not reach the
  "blocked/cyclic deps" exit. The `on_hold` and `required_running` checks further down use the same `required`
  list, so they are consistent with it. The new runner test `OnlyProposalLeft` (tests/test_chore_runner.py)
  covers the exact scenario: the runner exits as "all tasks done" with state `finished`, and the proposal stays
  `todo`. The behaviour change in `agents.py`, which is outside `touches`, is recorded as an assumption.
- TW-1 is resolved. In `fit_models()` (`tasks.py:475-483`) `fit` and the "easy" hiding are now computed over
  non-incident tasks only. Incidents are added back afterwards, and the result is sorted by
  `(kind_class, -difficulty)`, so a ready incident no longer suppresses the `low - 1` fallback for other tasks.
  I checked the cases: an incident below `low - 1` is kept, an incident above `top + 1` is still hidden as
  "hard", and the incident remains first because its kind class is 0. `test_incident_does_not_stop_the_easier_fallback`
  covers this.
- Criterion 1: `ranked()` sorts by `(kind_class, -dependents, prio, id)`. `KIND_CLASS` matches D29 item 2
  (incident 0, bug/feature 1, investigation/infra 2, chore 3), and a missing or unknown kind falls back to the
  `feature` class (D29 item 1). The chore-tier rules are unchanged: chores are dropped when any offerable
  non-chore task is ready or when `TASK_NO_CHORES` is set, and the capacity check stays in `offered()` and in the
  runner. The "hardest first" sort keeps the kind class first.
- Criterion 2: incidents rank first, are exempt from the difficulty-4 reservation and from the "easy" hiding,
  and stay first in `offered()` even when they are crowded or listed in `TASK_AVOID`. The runner's wait loop
  re-polls `ranked()` every 30 s, so a ready incident is picked up there. Deps still gate incidents, as the
  recorded assumption says.
- Criterion 3: proposals are filtered in `ranked()`, which covers `next`, claim without an id, and the runner.
  They are excluded from `required_ready()`, so they don't block chores. `claim <id>` refuses them unless
  `--force` is given. That exception is recorded as an assumption for a human to confirm, and it is consistent
  with D29's "an agent may draft it".
- `progress()` (`tasks.py:1199`) still counts proposals in the required progress total. This is a display
  metric and not an offering rule, so it is outside the criteria. Not reported.
- Criterion 4: `tests/test_priorities.py` (25 tests) covers each rule and is added to `.taskcheck`. I re-ran
  these at HEAD: `python3 -I tests/test_priorities.py` -> 25 OK; `python3 -I tests/test_chore_runner.py` -> 46 OK;
  `python3 -I tests/test_model_picking.py` -> OK.
- Evidence: `python tasks.py verify p1-priorities` still shows all four criteria unrecorded. The parent worker must
  record them before `done`. This is not a code finding.
- AGENTS.md step 1 now describes the new order, which matches the implementation. There are no secrets, no new
  dependencies and no security-relevant changes.

## Review conclusion

No material issues found.
