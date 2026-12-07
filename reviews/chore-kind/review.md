# Code Review

Date: 2026-12-07

Task: chore-kind - Chore kind, tier ranking, capacity cap, board sections, AGENTS.md

Scope: `git diff 1432aba..HEAD -- tasks.py AGENTS.md tests/test_chores.py .taskcheck`. Task commits are 5cee76c, 27093d4 and e762f3c. The heartbeat commit 7069d74 touches only `tasks/p1-board-branch.md` and is out of scope. This is the re-review after the fix for CR-1 and the test-writer's changes. I looked most closely at the changes in 27093d4..e762f3c.

Requirements:
- tasks/chore-kind.md (acceptance criteria and the interface contract: `is_chore`, `TASK_NO_CHORES`, `chore_cap`)
- tasks/chore-tier.md (parent design and Notes)
- AGENTS.md (project protocol); agents.py (format of the `status/<owner>` branches)
- reviews/chore-kind/review.md (previous revision), fixes.md, tests.md
- The repository has no SPEC.md, docs/ARCHITECTURE.md, docs/QUALITY.md or CLAUDE.md

Git range:
- Branch: main
- HEAD: e762f3c3bcc74a14e552f173d81b686c9b4d0f27
- Base/start: 1432aba41c784a6389f26a1803700b92f88e9f3f
- Commits reviewed: 3 (5cee76c, 27093d4, e762f3c). There are no uncommitted changes.

Summary: 0 P0, 0 P1, 0 P2, 0 P3

## P0 Critical

None.

## P1 High

None.

## P2 Medium

None.

## P3 Low

None.

## Review conclusion

No material issues found.

Previous finding CR-1 (splitting a chore turns its subtasks into required tasks) is resolved:
- `tasks.py:1313-1314`: `cmd_split`'s `create()` now writes `kind: chore` into each subtask's front matter when `is_chore(t)` holds. `t` is the task dict that `update()` passes to `extra(t)` (`tasks.py:599`), and `parse_text` fills `kind` in it, so the check works. Required tasks get no `kind` line, so they are unchanged.
- `test_splitting_a_chore_keeps_its_subtasks_chores` checks `is_chore` for the parent and both subtasks. It also checks that `status` still reports `required done: 0/2`, which shows the subtasks are not counted as required work. The test claims `c2` with `--force` before splitting. It has to, because `base` is ready and would otherwise block the chore claim, and `give_back` then passes `owned_by_me`.

Test changes checked against the code:
- `finish()` now claims only tasks whose file still says `status: todo`. This is correct. `cmd_claim`'s guard (`tasks.py:812-814`) returns LOST RACE for a task someone else holds that is not stale, even with `--force`, so the old helper would fail in `test_chores_offered_only_when_no_required_task_is_ready` and `test_cap_is_half_of_active_agents_rounded_down`. `cmd_done` with `--force` does not check ownership.
- `test_status_list_and_board_keep_chores_apart` now finishes `base` as well, so `required done: 1/2` matches `progress()`. The test also shows that the done chore `c2` is not counted.
- `agent_status(raw=...)` and `test_malformed_or_missing_status_data_does_not_count_as_an_agent` exercise every error path in `active_agents()` (`tasks.py:290-297`):
  - JSON that does not parse raises `ValueError`.
  - A JSON list or `null` raises `AttributeError` on `.get`.
  - A non-numeric `updated` raises `ValueError` in `float`.
  - A missing `updated` becomes 0, which is not fresh.
  - A branch without `status.json` gives an empty `show` output, which raises `ValueError`.

  So the expected `2 (1, 0)` is correct.
- `test_stale_required_task_is_ready_so_chores_wait` matches `analyze()`: a stale `in_progress` task counts as ready (`tasks.py:126`), so `required_ready()` blocks chores.

Everything my previous review found correct is unchanged (tier ranking, `TASK_NO_CHORES`, the capacity cap with the compare-and-swap guard, progress and sections, the AGENTS.md "Chores" section, `.taskcheck` listing `tests/test_chores.py`).

Note for the parent worker (process, not a code finding): neither this review nor the test-writer nor the fixer could run any Python. The sandbox refused `python3 -I tests/test_chores.py`. Nobody has executed the tests yet, so the conclusions above come from reading the code. Before any criterion is recorded with `tasks.py verify` (none is recorded yet), the parent must run `python3 -I tests/test_chores.py` and `.taskcheck` itself.

Out of scope (unchanged from the previous review): `agents.py` decides whether to start a session from `tasks.ranked()`, which ignores the chore cap. That belongs to `chore-runner`.
