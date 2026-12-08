# Test Report

Date: 2026-12-08

Task: p1-inbox (Inbox: propose, dedup, triage proposals, human accept/merge/close, shown apart on the board)

Scope: immutable base 9472b6c533cef7a4fcab4e4b8c8f256e4dca5329, measured HEAD 88de64f990aca31b61a6a997774bdc2c2708425f (branch main).
Task-owned code commits (after the parent's rebase): 89231dc (tasks.py, board.py, tests/test_inbox.py), 0344acc (dashboard web + built app), 88de64f (.taskcheck adds tests/test_inbox.py). The earlier hashes the parent gave (5a36bdd, b08c6f9) are the same changes: `git diff b08c6f9 HEAD` touches only `.taskcheck` and `tasks/p1-inbox.md`, so tasks.py, board.py and dashboard/ are byte-identical to the revision that was reviewed. Remaining commits in range (e110faf, c747e5c, 656c176, f2b906f) only touch `tasks/p1-inbox.md` (assumptions).
Uncommitted input: `tests/test_inbox.py` (this report's additions), git blob f6c9542565fa1a307223c1cb82bfe8f426e396ce. No production file is modified in the working tree.

Requirements:
- Acceptance criteria 1-5 of `tasks/p1-inbox.md` (via `python tasks.py show p1-inbox`, as relayed by the parent)
- Parent's design notes: closed/merged items become `dropped` with `closed:`/`closed_at:`/`merged_into:`; "recently closed" = within TASK_DEDUP_DAYS (default 30) using `closed_at` or the file's last commit time; `undrop` of a closed item returns it to the inbox; merge moves signatures and occurrences to the target
- Existing test conventions (`tests/test_inbox.py`, `dashboard/test_dashboard.py`)

## Test files changed

- `tests/test_inbox.py`

## Tests added or updated

Count: 17 new test methods (14 in `Inbox`, each also run in `InboxMigrated` with the board on its own branch, plus 3 in the new in-process class `InboxRendering`), i.e. 31 new test runs. The file now runs 53 tests (was 22). The sandbox in `setUp` now also copies `agents.py` (the dashboard server imports it). No existing assertion was changed or removed.

New tests:
- `test_propose_refuses_empty_title_and_comma_in_signature`
- `test_open_item_wins_over_recently_closed_one`
- `test_bad_dedup_days_is_refused`
- `test_done_item_within_window_dedups_and_can_be_merged_into`
- `test_merge_refuses_dropped_target_and_non_inbox_source`
- `test_triage_refusals_and_positional_close_reason`
- `test_accept_over_another_proposal_and_clearing_deps`
- `test_close_refusals`
- `test_inbox_lists_most_seen_first_with_details_and_closed_items`
- `test_undrop_merged_item_returns_to_inbox`
- `test_status_and_check_with_inbox_items`
- `test_inbox_chore_never_offered_even_without_required_work`
- `test_board_escapes_titles_and_shows_empty_inbox`
- `test_dashboard_snapshot_shows_inbox_items_apart` (runs `dashboard/server.py` `Board.refresh()`/`snapshot()` in a `python3 -I -B` subprocess against the sandbox)
- `InboxRendering.test_critical_path_ignores_inbox_items`
- `InboxRendering.test_inbox_html_counts_escapes_and_defaults`
- `InboxRendering.test_parse_proposal`

## Requirement coverage

All rows ran with `python3 -I -B tests/test_inbox.py` (53 tests, OK), with the board on main (`Inbox`) and migrated to its own branch (`InboxMigrated`).

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1 `propose` creates an inbox item; validation of id/kind/title/signature | `test_propose_creates_inbox_item_never_offered`, `test_propose_refuses_bad_input`, `test_propose_refuses_empty_title_and_comma_in_signature` | `python3 -I -B tests/test_inbox.py` | Pass |
| AC1 inbox items never offered by `next`/`claim` (also with `--force`, claim without id, chore-kind items when nothing required is ready) | `test_propose_creates_inbox_item_never_offered`, `test_inbox_chore_never_offered_even_without_required_work`, `test_undrop_merged_item_returns_to_inbox` | same | Pass |
| AC2 dedup on open item adds an occurrence | `test_same_signature_adds_occurrence`, `test_signature_on_accepted_item_dedups` | same | Pass |
| AC2 dedup on recently closed item (closed, done, merged target); open item preferred over a recently closed one; outside the window a new item | `test_closed_item_keeps_reason_and_dedup_honours_it`, `test_done_item_within_window_dedups_and_can_be_merged_into`, `test_open_item_wins_over_recently_closed_one`, `test_long_closed_item_no_longer_dedups`, `test_merge_moves_signature_and_occurrences` | same | Pass (see TW-1 for a window-measurement concern) |
| AC2 invalid TASK_DEDUP_DAYS refused | `test_bad_dedup_days_is_refused` | same | Pass |
| AC3 triage proposal stored (accept with kind/prio/deps, merge, close with reason; positional reason; refusals change nothing) | `test_triage_stores_proposals`, `test_triage_refusals_and_positional_close_reason`, `InboxRendering.test_parse_proposal` | same | Pass |
| AC4 `inbox` lists items with proposals, most seen first, details, `--all` shows closed with reasons | `test_triage_stores_proposals`, `test_inbox_lists_most_seen_first_with_details_and_closed_items` | same | Pass |
| AC4 `accept` uses / overrides the proposal (incl. overriding a non-accept proposal, clearing deps, bad prio) | `test_accept_uses_proposal_and_overrides`, `test_accept_over_another_proposal_and_clearing_deps` | same | Pass |
| AC4 `merge` moves signatures/occurrences; refuses itself, unknown, dropped target, non-inbox source; merge into done allowed | `test_merge_moves_signature_and_occurrences`, `test_merge_refuses_dropped_target_and_non_inbox_source`, `test_done_item_within_window_dedups_and_can_be_merged_into` | same | Pass |
| AC4 `close --reason` keeps the reason; empty reason / non-inbox / already closed refused; dedup honours it | `test_closed_item_keeps_reason_and_dedup_honours_it`, `test_close_refusals` | same | Pass |
| AC4 (design) `undrop` of a closed or merged item returns it to the inbox | `test_undrop_closed_item_returns_to_inbox`, `test_undrop_merged_item_returns_to_inbox` | same | Pass |
| AC5 BOARD.md and board.html show the inbox apart with its size; empty inbox; progress excludes inbox; titles escaped (HTML) and `|` can't break the Markdown table | `test_inbox_shown_apart_with_size`, `test_board_escapes_titles_and_shows_empty_inbox`, `InboxRendering.test_inbox_html_counts_escapes_and_defaults` | same | Pass |
| AC5 `list`/`status` show the inbox apart, required progress excludes it; `check` accepts the inbox status | `test_inbox_shown_apart_with_size`, `test_status_and_check_with_inbox_items` | same | Pass |
| AC5 dashboard snapshot: inbox items have state `inbox` and the new fields (source, signatures, occurrences, proposal, closed, closed_at, merged_into); critical path ignores inbox items; feed has propose/seen/triage/close events | `test_dashboard_snapshot_shows_inbox_items_apart`, `InboxRendering.test_critical_path_ignores_inbox_items` | same | Pass |
| AC5 dashboard Angular UI renders the inbox section and header count (`board.ts`, `app.ts`, `store.ts`, `drawer.ts`) | none | - | Not run: the Angular app has no test setup (no `*.spec.ts`, no `test` script in `dashboard/web/package.json`) and no browser was used. Only the server-side data the UI consumes is tested |

## Focused test execution

Command:

`python3 -I -B tests/test_inbox.py` (from any directory; absolute path used)

Result:

Pass: `Ran 53 tests in 45.925s OK`. A first run had 2 failures caused by a wrong test assumption (a non-number `--prio` is refused by argparse, not by `accept_fields`); the test was corrected to assert the argparse refusal.

## Full test execution

Command: each Python file of `.taskcheck` run individually with `python3 -I -B <absolute path>`:

| File | Result |
|---|---|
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
| tests/test_kinds.py | 24 OK |
| tests/test_inbox.py | 53 OK |
| dashboard/test_dashboard.py (not in `.taskcheck`) | 14 OK (only ResourceWarnings, pre-existing) |
| tests/test_publish.sh | Not run: my sandbox refused to execute `bash` scripts |

Result:

Pass for every Python suite; `tests/test_publish.sh` not run.

## .taskcheck

Result:

Not run as a whole: the `.taskcheck` command runs `bash` from the repo root, and my sandbox refused both `bash .taskcheck` and the compound command. Every Python file it lists passed when run on its own (table above); only `tests/test_publish.sh` was not run. The parent must run `.taskcheck` itself. `tests/test_inbox.py` is already in `.taskcheck` at HEAD (88de64f). No new test file was added, so `.taskcheck` needs no further change.

## Bugs found

No test fails. The findings below are behaviors where the requirement is ambiguous, so I did not add a failing test. The parent decides whether they are defects.

### Dedup window of a done or dropped item restarts with every occurrence

Finding ID:

`TW-1`

Test:

None in the suite (ambiguous; see below). Reproduced with a throwaway probe that subclassed `Inbox` (since deleted): a `dropped` task file with `signature: S:9` committed 20 days ago (GIT_COMMITTER_DATE). `propose n2 X --signature S:9` with `TASK_DEDUP_DAYS=10` before any occurrence gives `PROPOSED` (correct). After one `propose n1 X --signature S:9` (default 30 days, a DUPLICATE that records an occurrence), the same 10-day propose gives `DUPLICATE: signature S:9 is old (dropped). Recorded occurrence 2`.

Production source:

`tasks.py` `closed_time()` (falls back to `git log -1 --format=%ct -- tasks/<id>.md`) together with `seen_again()` (commits an occurrence to that file).

Requirement:

AC2 "matches an open or recently closed item".

Expected behavior:

The window counts from when the item closed. An occurrence is not a closure.

Actual behavior:

Items without `closed_at` (tasks finished with `done`, items dropped with `drop`) take their close time from the file's last commit. Every occurrence, or any later commit to the file, restarts the window. A signature that keeps coming back at least once per window is deduplicated into a done item forever. Items closed with `close`/`merge` are not affected because they have `closed_at`. The parent's design note says "closed_at or the file's last commit time", so this may be intended. A possible fix is to stamp `closed_at` on `done`/`drop`, or to skip `seen:` commits when looking up the time.

Severity:

Medium (if the window is meant to count from closure); otherwise a design choice to record as an assumption.

Fix required:

`Yes — production code must be fixed by the parent worker / fixer`, if the parent agrees with this reading of AC2. If not, record the behavior with `tasks.py assume`.

### `drop` + `undrop` puts an inbox item on the plan without `accept`

Finding ID:

`TW-2`

Test:

None in the suite (ambiguous). Probe: `propose a1 Finding`, `drop a1 --note nah`, `undrop a1` gives `UNDROPPED a1: back on the board`, and the status is `todo` (claimable).

Production source:

`tasks.py` `cmd_undrop()`: it only returns an item to the inbox when `closed` is set. An inbox item dropped with plain `drop` has no `closed`.

Requirement:

AC1 / design: only a human's `accept` puts an inbox item on the plan.

Expected behavior:

Probably back to `inbox`. Alternatively, `drop` could refuse inbox items and point to `close`.

Actual behavior:

The item becomes `todo` and agents can claim it. Both commands are human-only, so the risk is low.

Severity:

Low

Fix required:

`Yes — production code must be fixed by the parent worker / fixer`, if the parent considers this in scope. Otherwise record it as an assumption.

### Observations (no fix proposed)

- `accept <id> --deps <inbox item>` is accepted, and `check` reports `ok`. The accepted task then waits on an item that is not on the plan and cannot become `done` until it is accepted. No criterion covers this.
- The occurrence count starts at 0 for tasks that never had `occurrences:` (normal tasks). A DUPLICATE on such a task reports "Recorded occurrence 1", and merging an item into it gives `occurrences: 1 + n`. This is cosmetic.

## Coverage

Status: unavailable. No coverage tooling is configured or installed: `python3 -I -c "import coverage"` gives `ModuleNotFoundError: No module named 'coverage'`. Installing it is outside my authority. Almost all of the inbox behavior runs in `tasks.py` subprocesses (`subprocess.run([sys.executable, "tasks.py", ...])`), so the stdlib `trace` module cannot measure it without changing how the tests start the CLI. That would be a test-infrastructure change for the parent to decide.

Metric: whole-file coverage of task-changed production files: not measured.
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: p1-inbox; base 9472b6c533cef7a4fcab4e4b8c8f256e4dca5329; HEAD 88de64f990aca31b61a6a997774bdc2c2708425f; commits 89231dc, 0344acc, 88de64f (from `git log 9472b6c..HEAD` and the parent's prompt).
- Source/test snapshot identifier (including uncommitted inputs): HEAD 88de64f plus the uncommitted `tests/test_inbox.py` blob f6c9542565fa1a307223c1cb82bfe8f426e396ce.
- Exact included files; renamed/deleted/excluded files and reasons: scope would be `tasks.py`, `board.py`, `dashboard/web/src/app/{app,board,drawer,store,views}.ts`. Excluded: `dashboard/app/*` (generated build output), `dashboard/web/src/styles.css` (styles), `tests/test_inbox.py` (test), `.taskcheck` (configuration). None was measured.
- Provider/version, command, working directory, and test selection: none available (coverage.py not installed; no TS test runner).
- Run start/completion time and exit status: N/A
- Generated report paths and report hashes/run identifier: N/A
- Evidence outputs are fresh and inputs stayed unchanged: N/A (no coverage output exists; none from earlier runs is reused)
- Final run after latest test additions and production fixes: N/A. No production fixes were made. The test runs above are on the final test file.

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `tasks.py` | N/A (not measured) | N/A | N/A | N/A |
| `board.py` | N/A (not measured) | N/A | N/A | N/A |
| `dashboard/web/src/app/*.ts` | N/A (no test runner) | N/A | N/A | N/A |

Instead of a coverage report, I reviewed every new function in the task diff for exercised behavior:

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `tasks.py` `publish_file` (no-remote branch: local commit only) | propose on a clone without a remote | Not tested: every sandbox has a remote. Low risk; it mirrors `update()` |
| `tasks.py` `cmd_propose` retry loop (`refused()` / `lost_race()` / BUSY) | concurrent proposes racing for the same push | Not tested: needs a contended remote. Same pattern as other commands with existing race tests |
| `tasks.py` `cmd_inbox --pull` | sync before listing | Not tested; trivial |
| `tasks.py` `cmd_list --status inbox` | list only the inbox line | Not tested; low risk |
| `board.py` `render` feed verbs for `accept`/`merge` | activity feed wording | Event parsing tested through the snapshot feed (propose/seen/triage/close). Wording not asserted |
| `dashboard/web/src/app/*.ts` | inbox section, header count, drawer text, kind/column filters | Not testable here: no frontend test setup. Needs a manual or browser check (follow-up) |

## Unable to test

- Angular dashboard rendering (inbox section, `inbox:` header count, drawer text, inbox items left out of columns/chores/kind counts): no frontend test framework exists and no browser was available. The parent should verify it in the running dashboard if the criterion requires the UI itself.
- `tests/test_publish.sh` and the `.taskcheck` command as a whole: my sandbox refused to execute `bash`. The parent must run `.taskcheck`.
- Coverage: no coverage tool is installed (see Coverage).
- Push-race and no-remote paths of `propose`: they need a contended or missing remote. They follow the existing `update()` pattern.

## Summary

Tests and task-scoped coverage are sufficient; no production defects found. Caveats: the 31 new test runs all pass on the reviewed code, and the related suites pass. Coverage could not be measured because no tool is installed. `.taskcheck` and `tests/test_publish.sh` were not run by me and must be run by the parent. TW-1 (the dedup window restarts with each occurrence for done or dropped items) and TW-2 (`drop`+`undrop` bypasses `accept`) are ambiguous against the criteria. The parent should decide whether each is a defect for the `fixer` or an assumption to record.
