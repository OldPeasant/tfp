# Test Report

Date: 2026-12-08

Task: p1-inbox - Inbox status and human confirmation

Scope: immutable base 9472b6c533cef7a4fcab4e4b8c8f256e4dca5329, reviewed revision 0a23b7c35deb03a63c732cc794e767d7480f03b4 (HEAD, branch main). This report replaces the earlier one, which described the pre-fix revision 88de64f.
Task-owned code commits (from `git log 9472b6c..HEAD` and the parent's prompt): 387b4d9 (tasks.py, board.py, tests), 68963ad (dashboard), 55aebe1 (`.taskcheck`), 10d4969 (tests, reports), f9bf5da and f43b22c (review fixes CR-1..CR-7: tasks.py, dashboard actions.ts/graph.ts and bundle, tests), 0a23b7c (fixes.md only). The other commits in the range are board events (`heartbeat:`, `assume:`, `claim:`/`done:` of other tasks, `Board:`) and other tasks' files. They are not part of this task.
Uncommitted inputs at measurement time: `tests/test_inbox.py` with this report's additions, sha256 62c99b2dc2847893a320f629a4235cba872df024c7b815b1ba1ec4277d5c97a9. Production files are unchanged from HEAD: `tasks.py` sha256 347cc07f3afa4d7cc2fd6eb3d2774680cfaf4cdf01e6171c07ee64bb6f1935c7, `board.py` sha256 0dff38347eb8270d601305d6b30be737b661b133467ffb0460cf995d864bd0eb. `reviews/p1-inbox/review.md` was also modified in the working tree by the code-reviewer running in parallel. That file is not a test input.

Requirements:
- Acceptance criteria 1-5 of `tasks/p1-inbox.md` (`python3 tasks.py show p1-inbox`), and the 4 recorded assumptions there (closed/merged become `dropped` with `closed`/`closed_at`/`merged_into`; TASK_DEDUP_DAYS window; `triage` command; `propose` pushes)
- `reviews/p1-inbox/review.md` (CR-1..CR-7) and `reviews/p1-inbox/fixes.md`, to target tests at the fixed behavior
- `AGENTS.md`; existing conventions in `tests/test_inbox.py` and the other `tests/test_*.py` files

## Test files changed

- `tests/test_inbox.py`

## Tests added or updated

Count: 6 new test methods in `Inbox`. Each also runs in `InboxMigrated` (board on its own branch), so there are 12 new runs, 1 of them skipped by design (see below). The file now has 81 runs (was 69). No existing test or assertion was changed or removed.

- `test_propose_reports_a_refused_push_as_push_failure`: CR-5, the `refused()` branch. A `pre-receive` hook on the remote declines every push. `propose` exits with `PUSH FAILED ... the remote refuses the push`, not with BUSY/"lost the push race", and nothing reaches the remote. The fixer's test only covered the network-failure branch.
- `test_dropped_inbox_item_keeps_dedup_and_its_close_time`: CR-1 plus CR-2. An inbox item closed with `drop` stays a dedup target, reported as "closed: dropped: <note>; it stays closed". `closed_at` does not move when an occurrence is recorded. `inbox --all` lists the item. With a 0-day window, a new item is proposed.
- `test_dropped_plan_task_dedups_from_its_drop_time`: CR-2. When `drop` closes an accepted (todo) item, it sets `closed_at` and not `closed`. The item still dedups, an occurrence leaves `closed_at` unchanged, and the window applies.
- `test_done_window_uses_this_items_done_commit_not_a_longer_id`: CR-2, the `git log --grep=^(done|drop): <id> ` path. `a1` was done 20 days ago and `a10` was done today. With a 10-day window, `a1`'s signature opens a new item, so `a10`'s `done:` commit is not taken for `a1`. `a10`'s own signature still dedups.
- `test_done_item_without_done_commit_ignores_occurrence_commits`: CR-2, the last-resort path in `closed_time`. A done task file committed by hand 20 days ago, with no `done:` event, gets an occurrence today. With a 10-day window, a new item is still proposed, so the `seen:` commit was skipped. This test is skipped in `InboxMigrated` because the scenario writes the task straight to main, which the board branch does not do.
- `test_inbox_item_cannot_be_split_or_extended`: CR-1, the other `give_back` and ownership paths. `split` (which goes through `give_back`) refuses with `REFUSED: a1 is in the inbox` and creates no subtasks. `extend` refuses. The item stays in the inbox.

## Requirement coverage

All rows ran with `python3 -I tests/test_inbox.py` (81 runs, OK, 1 skipped) on HEAD 0a23b7c plus the test file above, both board layouts.

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1 `propose` creates an inbox item, with validation of id, kind, title and signature, and pushes it | `test_propose_creates_inbox_item_never_offered`, `test_propose_refuses_bad_input`, `test_propose_refuses_empty_title_and_comma_in_signature` | `python3 -I tests/test_inbox.py` | Pass |
| AC1 a failing or refused push is reported as a push failure (CR-5) | `test_propose_reports_a_failing_push_as_push_failure`, `test_propose_reports_a_refused_push_as_push_failure` | same | Pass |
| AC1 `next`/`claim` never offer inbox items (also `claim --force`, claim without an id, chore-kind items) | `test_propose_creates_inbox_item_never_offered`, `test_inbox_chore_never_offered_even_without_required_work`, `test_undrop_merged_item_returns_to_inbox` | same | Pass |
| AC1/D13 no other command puts an inbox item on the plan: release/hold (with or without `--force`), split, extend, drop+undrop (CR-1) | `test_release_and_hold_refuse_inbox_items`, `test_inbox_item_cannot_be_split_or_extended`, `test_drop_then_undrop_inbox_item_returns_to_inbox` | same | Pass (see TW-3 for `done --force`) |
| AC2 dedup onto an open item adds an occurrence; concurrent proposes of one signature make one item | `test_same_signature_adds_occurrence`, `test_signature_on_accepted_item_dedups`, `test_concurrent_proposes_of_one_signature_make_one_item`, `test_first_duplicate_counts_the_item_as_seen_once` | same | Pass |
| AC2 dedup onto a recently closed item (closed, dropped, done, merge target); an open item wins; outside the window a new item; bad TASK_DEDUP_DAYS is refused | `test_closed_item_keeps_reason_and_dedup_honours_it`, `test_long_closed_item_no_longer_dedups`, `test_open_item_wins_over_recently_closed_one`, `test_done_item_within_window_dedups_and_can_be_merged_into`, `test_merge_moves_signature_and_occurrences`, `test_bad_dedup_days_is_refused`, `test_dropped_inbox_item_keeps_dedup_and_its_close_time`, `test_dropped_plan_task_dedups_from_its_drop_time` | same | Pass |
| AC2 the window counts from closure, not from later occurrences or edits (CR-2), on all three `closed_time` paths | `test_occurrence_on_done_item_does_not_extend_its_window`, `test_done_window_uses_this_items_done_commit_not_a_longer_id`, `test_done_item_without_done_commit_ignores_occurrence_commits` (main layout only), `test_dropped_inbox_item_keeps_dedup_and_its_close_time`, `test_dropped_plan_task_dedups_from_its_drop_time` | same | Pass |
| AC3 triage proposal stored (accept with kind/prio/deps, merge, close with a reason); refusals change nothing; deps and merge targets off the plan refused (CR-6) | `test_triage_stores_proposals`, `test_triage_refusals_and_positional_close_reason`, `test_accept_and_triage_refuse_deps_off_the_plan`, `InboxRendering.test_parse_proposal` | same | Pass |
| AC4 `inbox` lists items with their proposals, most seen first, last seen (CR-7), a shell-quoted confirm line (CR-3), notes that contain ` -- `; `--all` shows closed items with their reasons | `test_triage_stores_proposals`, `test_inbox_lists_most_seen_first_with_details_and_closed_items`, `test_inbox_confirm_line_is_shell_quoted_and_notes_parse` | same | Pass |
| AC4 `accept` uses or overrides the proposal | `test_accept_uses_proposal_and_overrides`, `test_accept_over_another_proposal_and_clearing_deps`, `test_accept_and_triage_refuse_deps_off_the_plan` | same | Pass |
| AC4 `merge` moves signatures and occurrences, and refuses itself, unknown targets, dropped targets and non-inbox sources | `test_merge_moves_signature_and_occurrences`, `test_merge_refuses_dropped_target_and_non_inbox_source`, `test_done_item_within_window_dedups_and_can_be_merged_into` | same | Pass |
| AC4 `close --reason` keeps the reason and dedup honours it; undrop of a closed, merged or dropped inbox item returns it to the inbox | `test_closed_item_keeps_reason_and_dedup_honours_it`, `test_close_refusals`, `test_undrop_closed_item_returns_to_inbox`, `test_undrop_merged_item_returns_to_inbox`, `test_drop_then_undrop_inbox_item_returns_to_inbox` | same | Pass |
| AC5 BOARD.md and board.html show the inbox apart, with its size; empty inbox; escaping; `list`/`status`/`check` | `test_inbox_shown_apart_with_size`, `test_board_escapes_titles_and_shows_empty_inbox`, `test_status_and_check_with_inbox_items`, `InboxRendering.test_inbox_html_counts_escapes_and_defaults`, `InboxRendering.test_critical_path_ignores_inbox_items` | same | Pass |
| AC5 dashboard server snapshot: inbox state and fields, feed events, critical path | `test_dashboard_snapshot_shows_inbox_items_apart` | same; also `python3 -I dashboard/test_dashboard.py` | Pass |
| AC5 dashboard Angular UI: inbox section and count; drawer offers no claim/hold/drop for inbox items; graph leaves inbox items out (CR-4) | none | - | Not run: `dashboard/web` has no test setup (no spec files and no test script), and no browser was used. Only the server data that the UI reads is tested |

## Focused test execution

Command:

`python3 -I tests/test_inbox.py -k refused_push -k dropped_inbox -k dropped_plan -k longer_id -k without_done_commit -k split_or_extended -v`

Result:

Pass (12 runs, 1 skipped: the hand-made done file is not possible on the migrated board).

## Full test execution

Command: `python3 -I tests/test_inbox.py` (2026-12-08T08:30:26Z to 08:31:46Z), then each Python suite from `.taskcheck` separately with `python3 -I <file>`:

| File | Result |
|---|---|
| tests/test_inbox.py | 81 OK (1 skipped) |
| tests/test_agent_settings.py | 14 OK |
| tests/test_board_branch.py | 49 OK |
| tests/test_skip_touches.py | 7 OK |
| tests/test_sync_merge.py | 4 OK |
| tests/test_assumptions.py | 6 OK |
| tests/test_done_gate.py | 16 OK |
| tests/test_wip_backup.py | 9 OK |
| tests/test_quality_gate.py | 22 OK |
| tests/test_overbudget.py | 9 OK |
| tests/test_chores.py | 18 OK |
| tests/test_extras.py | 33 OK |
| tests/test_chore_runner.py | 44 OK |
| tests/test_board_limits.py | 21 OK |
| tests/test_kinds.py | 25 OK |
| dashboard/test_dashboard.py (not in `.taskcheck`) | OK (only a ResourceWarning about an unclosed socket) |
| tests/test_publish.sh | Not run: my sandbox denied running `bash` |

Result:

Pass for every Python suite. `tests/test_publish.sh` was not run.

## .taskcheck

Result:

Not run as a whole: my sandbox denied `bash .taskcheck` (and `bash tests/test_publish.sh`). Every Python suite it lists passed when run on its own (table above). The parent must run `.taskcheck`. No test file was added, so `.taskcheck` needs no change.

## Bugs found

No test fails, and no production defect against an acceptance criterion was found. The fixes for CR-1..CR-7 behave as described in `fixes.md`. TW-1 and TW-2 from the earlier report were fixed as CR-2 and CR-1 and are now covered by tests.

One observation. It is ambiguous against the criteria, so it has no failing test, and the parent should decide on it:

### `done --force` closes an inbox item without accept, merge or close

Finding ID:

`TW-3`

Test:

None in the suite (ambiguous). Probe (a throwaway `Inbox` subclass, not kept): `propose a1 Finding`, then `done a1 --force --skip-check` gives exit 0 and `DONE a1`, and `status` becomes `done`.

Production source:

`tasks.py` `cmd_done` guard (`None if a.force else owned_by_me(t)`, around line 1598). It has no inbox check, unlike `claim` and, after CR-1, `give_back`.

Requirement:

D13 / AC4: an inbox item leaves the inbox through a human's `accept`, `merge` or `close`. AC1 (never offered or claimed) is not violated.

Expected behavior:

Probably `REFUSED: a1 is in the inbox ...`, as `release --force` now does. Alternatively, accept it as a deliberate escape hatch for humans.

Actual behavior:

The item becomes `done` without a recorded reason (`closed:` empty). Dedup still finds it through its `done:` commit, but `inbox --all` does not list it as closed.

Severity:

Low (needs `--force`, which is a human or override path; the quality gate also applies where `docs/QUALITY.md` exists).

Fix required:

`Yes — production code must be fixed by the parent worker / fixer`, only if the parent treats it as in scope. Otherwise record it with `tasks.py assume` or file a follow-up task.

## Coverage

Status: unavailable. No coverage tool is installed or configured: `python3 -c "import coverage"` gives `ModuleNotFoundError: No module named 'coverage'`, and the repo has no `.coveragerc`, `setup.cfg`, `pyproject.toml` or `tox.ini`. Installing a tool is outside my authority. The inbox behavior also runs in `tasks.py` subprocesses, so measuring it would need subprocess coverage set up (COVERAGE_PROCESS_START / sitecustomize). That is a test-infrastructure decision for the parent.

Metric: whole-file coverage of task-changed production files: not measured.
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: p1-inbox; base 9472b6c533cef7a4fcab4e4b8c8f256e4dca5329; HEAD 0a23b7c35deb03a63c732cc794e767d7480f03b4; code commits 387b4d9, 68963ad, 55aebe1, 10d4969, f9bf5da, f43b22c (from `git log 9472b6c..HEAD` and the parent's prompt)
- Source/test snapshot identifier (including uncommitted inputs): HEAD 0a23b7c plus uncommitted `tests/test_inbox.py` sha256 62c99b2dc2847893a320f629a4235cba872df024c7b815b1ba1ec4277d5c97a9; `tasks.py` and `board.py` are unmodified (hashes in Scope)
- Exact included files; renamed/deleted/excluded files and reasons: the scope would be `tasks.py`, `board.py` and `dashboard/web/src/app/{actions,app,board,drawer,graph,store,views}.ts`. Excluded: `dashboard/app/*` (built bundle), `dashboard/web/src/styles.css` (styles), `templates/*`, docs, `.taskcheck`, and the test files. No file was measured.
- Provider/version, command, working directory, and test selection: none available
- Run start/completion time and exit status: N/A
- Generated report paths and report hashes/run identifier: N/A
- Evidence outputs are fresh and inputs stayed unchanged: N/A (no coverage output exists; nothing from earlier runs is reused)
- Final run after latest test additions and production fixes: yes for the tests (every run above is on the final code and test file); coverage N/A

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `tasks.py` | N/A (not measured) | N/A | N/A | N/A |
| `board.py` | N/A (not measured) | N/A | N/A | N/A |
| `dashboard/web/src/app/*.ts` | N/A (no test runner) | N/A | N/A | N/A |

Without a tool, I went through the new and changed functions by hand and listed what no test exercises:

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `tasks.py` `closed_time` (3 paths) | CR-2 window from closure | Covered now: `closed_at`, `done:`/`drop:` grep, last non-`seen:` commit (tests above) |
| `tasks.py` `cmd_propose` `refused()` branch | CR-5 | Covered now: `test_propose_reports_a_refused_push_as_push_failure` |
| `tasks.py` `give_back` inbox guard via `split` | CR-1 | Covered now: `test_inbox_item_cannot_be_split_or_extended` |
| `tasks.py` `cmd_done` with `--force` on an inbox item | D13 | Not tested as a requirement: ambiguous, reported as TW-3 |
| `tasks.py` `publish_file` local-commit branch (clone without a remote) | propose without a remote | Not tested: every test sandbox has a remote. It mirrors `update()`. Low risk |
| `tasks.py` `cmd_list --status inbox` | list only the inbox line | Not tested; low risk |
| `board.py` feed wording for `accept`/`merge` events | activity feed text | Event parsing is tested through the snapshot feed; the wording is not asserted |
| `dashboard/web/src/app/*.ts` (inbox section, drawer offers, graph filter) | AC5, CR-4 | Not testable here (no frontend test setup and no browser). Follow-up: a manual or browser check |

## Unable to test

- Angular dashboard rendering and the CR-4 changes (drawer offers, graph filter): no frontend test framework and no browser. The parent should check it in the running dashboard if AC5 is meant to cover the UI itself.
- `.taskcheck` as a whole and `tests/test_publish.sh`: my sandbox denied `bash`. The parent must run them.
- Coverage: no tool installed (see Coverage).
- The `closed_time` last-resort path on the migrated board: no realistic way to write a done file to the board branch without `tasks.py`. It is covered on the main layout.

## Summary

Tests and task-scoped coverage are sufficient; no production defects found. Caveats: coverage could not be measured because no tool is installed, and `.taskcheck` and `tests/test_publish.sh` must be run by the parent. TW-3 (`done --force` closes an inbox item without accept, merge or close) is ambiguous and left for the parent to decide. Reviewed revision: 0a23b7c35deb03a63c732cc794e767d7480f03b4.
