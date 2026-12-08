# Code Review

Date: 2026-12-08

Task: model-aware-picking - Model-aware picking: task difficulty, per-task model, reserve scarce models

Scope: `git diff 9472b6c..HEAD` on branch main (task commits fa6b549, 595af99, 3289117, a4a46f5, b1dc648, plus the test-writer commit c014b8f that landed during the review and only touches `tests/test_model_picking.py` and `reviews/model-aware-picking/tests.md`). Committed changes only; the working tree was clean at the end of the review.

Requirements:
- Task acceptance criteria (`python tasks.py show model-aware-picking`, 17 criteria) and task notes
- AGENTS.md (task protocol, Evidence, quality gate)
- Parent instructions: check the merge of `kind` (p1-kinds) with `difficulty` in tasks.py, runner integration, backward compatibility with AGENT_MODELS unset, maintainability
- Existing code conventions in tasks.py / agents.py / board.py and the existing test suites listed in `.taskcheck`

Git range:
- Branch: main
- HEAD: c014b8f60774805c69f98b8c02fe8c53e01d2e8c
- Base/start: 9472b6c533cef7a4fcab4e4b8c8f256e4dca5329
- Commits reviewed: 6

Summary: 0 P0, 1 P1, 1 P2, 1 P3

## P0 Critical

None.

## P1 High

- [ ] **CR-1 | `.taskcheck` fails: test_kinds.py still expects the BOARD.md table without the Difficulty column**
    - File: `tasks.py:2216` (new `| Difficulty |` column in `cmd_graph`); failing assertion at `tests/test_kinds.py:158` (and the row assertions at lines 159-160)
    - Category: Integration
    - Problem: The rebase onto main brought in `tests/test_kinds.py` (p1-kinds), which asserts `"| Task | Status | Owner | Unblocks | Ready | Kind |"` and rows such as `"| b1 | todo |  | 0 | yes | bug |"` in BOARD.md. This task changed the table to `| Task | Status | Owner | Unblocks | Difficulty | Ready | Kind |` with a difficulty cell in every row. Running `python3 -I tests/test_kinds.py` gives `FAILED (failures=1)`: `test_graph_shows_and_filters_kind` fails with exactly that assertion. `test_kinds.py` is in `.taskcheck` and runs before `test_model_picking.py`, so `.taskcheck` exits with `FAIL tests/test_kinds.py`. The `tests.md` report says the test-writer could not run `test_kinds.py` or `.taskcheck`, so nothing recorded so far has caught this.
    - Why it matters: `tasks.py done` runs `.taskcheck` on the merged result and will refuse the task. The merge of `kind` and `difficulty` in the graph/BOARD.md output is otherwise correct, but the test contract for that output was not updated.
    - Suggested fix: Update the three BOARD.md assertions in `tests/test_kinds.py` to the new header and row format (for example `| b1 | todo |  | 0 | 2 | yes | bug |`). The new column is required by the criterion "`list`, `next`, `BOARD.md` and board.html show the difficulty". Then run the full `.taskcheck` and record the result.

## P2 Medium

- [ ] **CR-2 | `ready_since()` ignores the task's creation when its dependencies were done earlier, so the reservation is skipped for new difficulty-4 tasks**
    - File: `tasks.py:390-401` (`times = [...]` at line 400, `return ... max(times)` at line 401)
    - Category: Correctness
    - Problem: For a task with dependencies, `ready_since` returns the latest dependency "done" commit time and never looks at the commit that created the task. A difficulty-4 task created now with `--deps` on a task finished hours ago (`tasks.py new x --deps <done-task> --difficulty 4`, or a `split` subtask that depends on an existing done task) gets a "ready since" hours in the past. `reserved()` then treats its grace period as already over, and a non-fable agent takes it right away even though a fable agent is alive. The criterion defines "ready since" as "the commit that marked its last dependency done, or its creation". A task cannot be ready before it exists, so the time should be the later of the two. The tests only cover "created long ago, dependency done just now" (`ReservationReadySince`), not "dependency done long ago, created just now".
    - Why it matters: The reservation is the core of the scarce-model feature. In the common case of new hard work built on finished work, it silently does nothing.
    - Suggested fix: Return `max(creation_time, *dependency_done_times)`. The creation time is the `--diff-filter=A` lookup already used for tasks without deps. Add a test where the dependency is done with a backdated commit and the difficulty-4 task is created afterwards, and check that it stays reserved while a fable agent is live.

## P3 Low

- [ ] **CR-3 | `--models` accepts full model names, but the session always gets the `MODEL_MAP` alias**
    - File: `agents.py:153-157` (`session_model` returns `mapping[lv]`); help text in `model_list` (`agents.py:143-149`) and the `--models` argument help
    - Category: Quality
    - Problem: `model_list` explicitly accepts "full model names containing one of them" (for example `--models claude-opus-4-1`). `session_model` only uses those names to work out levels and then passes `MODEL_MAP[level]` (`opus`) to `--model`. So an operator who names a specific model gets a different one, and nothing tells them. The only real override is `--model-map`.
    - Why it matters: This is a small but misleading CLI contract, and it can quietly run a different model than the operator asked for.
    - Suggested fix: Use the agent's own model name for that level when it is not a bare alias, or state in the `--models` help (and TEAM.md) that `--models` only selects levels and `--model-map` picks the exact model.

## Review conclusion

Material issues found; fix before completing the task.

Notes on what was verified and found correct:
- **Merge of `kind` and `difficulty`:** correct in `parse_text`, `write_new`, `cmd_split` (kind line and difficulty line, subtasks inherit unless the split file says otherwise), `parse_split`, `cmd_list` (header and row widths match), `cmd_graph` and board.py.
- **Escalation:**
  - It applies only to counted `release` (not `--handoff`, `hold` or `split`) and to `redo`, is capped at 4, and is logged in the task's line.
  - `unhold` leaves the difficulty alone.
- **Ranking:** `ranked()` with AGENT_MODELS unset, or with `[]`, returns the old order unchanged. The default runner models (`haiku,sonnet,opus`) give low=1 and top=3, so there is no reordering and only the difficulty-4 reservation applies.
- **Explicit claims:** `claim <id>` bypasses the filter and the reservation.
- **Runner:**
  - The waiting branch (`agents.py`, before the generic "nothing ready" branch) never reaches the "blocked" exit.
  - The runner's own `claim` inherits `TASK_OWNER`/`TASK_LEASE`/`AGENT_MODELS`/`TASK_NO_CHORES`.
  - `--model` is not added when `--cmd` already has one.
- **Status and dashboard:** `models` is published in the status, and `agents.py status`, board.html and the dashboard show it. The built bundle includes the difficulty.
- **Tests run in this review:** `tests/test_model_picking.py`, `test_overbudget.py`, `test_chore_runner.py`, `test_chores.py`, `test_wip_backup.py`, `test_board_limits.py`, `test_extras.py`, `test_agent_settings.py`, `test_skip_touches.py` and `test_board_branch.py` pass. `test_kinds.py` fails (CR-1).
- **Not run here:** `test_sync_merge.py`, `test_assumptions.py`, `test_done_gate.py`, `test_quality_gate.py` and `test_publish.sh`.
- **Acceptance-criteria evidence:** none is recorded yet with `tasks.py verify`; the parent worker must record it.
