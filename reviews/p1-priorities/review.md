# Code Review

Date: 2026-12-08

Task: p1-priorities - Ranking across kinds

Scope: `git diff 19d8a0b..HEAD` (task commits 7b39131, c7f78ea), committed changes only

Requirements:
- Task p1-priorities acceptance criteria and recorded assumptions (`python tasks.py show p1-priorities`)
- Design: `origin/next-level:docs/next-level/boards/phase-1-continuous-board.md`, "Decided (D29)" item 2 and the p1-priorities section
- AGENTS.md (chores, protocol); existing chore-tier and model-picking behaviour in tasks.py and agents.py

Git range:
- Branch: main
- HEAD: c7f78ea8ecb07860cae519a11abb6cfada7bff61
- Base/start: 19d8a0bfc4df80c84499bf8e0112805458b092b6
- Commits reviewed: 2

Summary: 0 P0, 0 P1, 1 P2, 0 P3

## P0 Critical

None.

## P1 High

None.

## P2 Medium

- [ ] **CR-1 | Runner reports "blocked" and exits when only proposals are left open**
    - File: `agents.py:850` (with the new `tasks.py:498` filter)
    - Category: Integration
    - Problem: `agents.py` still counts every non-chore task as required work (`required = [... not tasks.is_chore(t)]`,
      `required_open = ...`), but `ranked()` now never offers a proposal. When the only open non-chore work is a
      `todo` proposal and no chore is ready, the loop goes through: `ready == []`, the "required tasks are ready,
      none for our models" check is empty (`tasks.ranked(ts, [])` drops proposals), the proposal is neither on
      hold nor in progress, so the runner publishes `state="blocked"` with "nothing ready: blocked or cyclic deps?"
      and exits (`agents.py:917-926`). Before this task the proposal was simply claimed. While proposals stay
      open, `chore_budget(..., required_open=True)` also applies the larger `RESERVE_OPEN` token reserve for
      chores. The recorded assumption mentions this and leaves it unchanged because `agents.py` is outside the
      task's `touches`.
    - Why it matters: a board where the only open item waits for a human decision on a proposal is a normal
      state under D29. In that state every runner reports a false "blocked/cyclic deps" and stops, which sends
      the operator to `tasks.py check` for a problem that does not exist. The status/dashboard shows the runners
      as blocked, not as waiting for a human.
    - Suggested fix: in `agents.py`, leave non-offerable kinds out of `required` (`tasks.offerable(t)`), or treat
      open proposals like the `on_hold` case ("waiting for a human: <ids>"). Because `agents.py` is outside this
      task's touches, a follow-up task (`new ... --touches agents.py`) is enough, as long as it is filed and not
      only noted as an assumption.

## P3 Low

None.

## Review notes (no finding)

- Criterion 1: `ranked()` sorts by `(kind_class, -dependents, prio, id)`. `KIND_CLASS` matches D29 item 2, a
  missing kind counts as `feature` (D29 item 1). The chore-tier rules are unchanged: chores are still dropped when
  any non-chore offerable task is ready or `TASK_NO_CHORES` is set, and `offered()` keeps the capacity check.
  `required_ready()` now excludes proposals, so a ready proposal does not block chores (consistent with the
  assumption, tested). The "hardest first" sort for agents with a strong weakest model keeps the kind class first
  (`tasks.py:481`).
- Criterion 2: incidents rank first and are exempt from the difficulty-4 reservation and the "easy" filter. The
  `offered()` sort keeps them first even when they are crowded or in `TASK_AVOID`. Incidents too hard for the
  models stay hidden, and deps still gate them, as the recorded assumptions say. The runner re-polls `ranked()`
  every 30 s while it waits for deps, so a ready incident gets picked up. I checked the `fit_models` fallback
  (`fit = [>= low] or [>= low-1]`, then incidents added back) for incidents below, at and above `low`, and found
  no ordering or loss problems.
- Criterion 3: proposals are filtered out of `ranked()` (so also `next`, claim without an id, and the
  `agents.py` ready list) and are refused by `claim <id>` unless `--force` is given. That exception is recorded as
  an assumption for a human to confirm.
- Criterion 4: `tests/test_priorities.py` (16 tests) covers class order, ties inside a class, CLI `next`, chore
  rules, incident exemptions (reserved, easy, crowded, avoided, too hard) and proposal ranking and claiming. The
  test is added to `.taskcheck`. I re-ran `python3 -I tests/test_priorities.py` (16 OK),
  `tests/test_model_picking.py` (77 OK) and `tests/test_chores.py` (18 OK). The "runner waiting on deps" case is
  tested through `ranked(ts, ['sonnet'])` and `claim`, not through the `agents.py` loop itself. That is acceptable
  because the loop only calls `ranked()` and `claim`.
- No criteria have recorded evidence yet (`tasks.py verify p1-priorities` shows all four open). This is expected
  at this stage, and the parent worker must record it.
- No secrets, no new dependencies, no security-relevant changes.

## Review conclusion

Material issues found; fix before completing the task. CR-1 is P2 and its root cause is outside this task's
`touches`. It counts as resolved once a follow-up task for `agents.py` has been filed, or once the parent records a
disposition explaining why it is accepted.
