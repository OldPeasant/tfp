# Fix Report

Date: 2026-12-08

Task: p1-inbox - Inbox status and human confirmation

Scope: the current task. Findings CR-1..CR-7 from `reviews/p1-inbox/review.md`, plus TW-1 and TW-2 from `reviews/p1-inbox/tests.md`. The test-writer reported no failing test and no production defect. TW-1 and TW-2 were left open as ambiguous, and they are the same issues as CR-2 and CR-1. Task base commit: 9472b6c533cef7a4fcab4e4b8c8f256e4dca5329. An earlier fixer session made most of the fixes in f9bf5da. This session checked each of them against the current code, then made the CR-7 follow-up in f43b22c.

## Fixed findings

### CR-1 / TW-2 - Commands other than `accept` move an inbox item onto the plan

Files changed:
- `tasks.py` (`give_back`, `cmd_drop`, `cmd_undrop`), in f9bf5da
- `tests/test_inbox.py`, in f9bf5da

Problem:
`release --force` and `hold --force` could turn an inbox item into `todo`. So could `drop` followed by `undrop`. None of these went through `accept`.

Fix:
- `give_back` now refuses inbox items before `save_work` and again in its compare-and-swap guard, even with `--force`. It prints `REFUSED: <id> is in the inbox ...`.
- `drop` of an inbox item records `closed: dropped: <note>`, sets `closed_at` and clears the proposal. `undrop` then returns the item to the inbox, the same as for items closed with `close` or `merge`.
- `undrop` of a normal task clears the new `closed_at` and returns it to `todo` as before.

Checked: in the current code, `give_back` (used by `release` and `hold`) checks for INBOX at both points. `cmd_drop` sets `closed` only for inbox items. `cmd_undrop` treats `closed` as "back to the inbox" and `closed_at` alone as "back on the board". Tests: `test_release_and_hold_refuse_inbox_items` and `test_drop_then_undrop_inbox_item_returns_to_inbox`.

Validation:
- `python3 -I tests/test_inbox.py` - Pass (69 tests, both the normal and the migrated board)

### CR-2 / TW-1 - The dedup window for done and dropped items slides with every occurrence

Files changed:
- `tasks.py` (`cmd_drop`, `closed_time`), in f9bf5da
- `tests/test_inbox.py`, in f9bf5da

Problem:
`closed_time` used the last commit that touched the task file. Every `seen:` occurrence (and any later edit) is such a commit, so a done item that keeps being reported deduplicated forever.

Fix:
- `drop` now stores `closed_at`.
- For items without `closed_at`, `closed_time` uses the commit whose message starts with `done: <id> ` or `drop: <id> ` (`git log -E --grep`, on the board ref).
- As a last resort it uses the last commit of the file that is not a `seen:` commit.

Checked: the `done` and `drop` messages in `update()` are `done: <id> by ...` and `drop: <id> by ...`, on main or on the `board` branch, which matches the grep. Test `test_occurrence_on_done_item_does_not_extend_its_window` backdates the done item by 20 days and adds a later `verify` edit and an occurrence. A 10-day window then creates a new item.

Validation:
- `python3 -I tests/test_inbox.py` - Pass

### CR-3 - The `confirm:` line puts an unquoted triage reason into a shell command

Files changed:
- `tasks.py` (`cmd_inbox`), in f9bf5da
- `tests/test_inbox.py`, in f9bf5da

Problem:
The close reason, written by the triage agent from untrusted finding text, went verbatim inside double quotes in a command meant to be pasted into a shell.

Fix:
The ids, the merge target and the reason are quoted with `shlex.quote`.

Checked: `test_inbox_confirm_line_is_shell_quoted_and_notes_parse` uses a reason containing `"`, `$(...)`, a backtick, `'` and ` -- `. `shlex.split` of the printed line gives back exactly that reason.

Validation:
- `python3 -I tests/test_inbox.py` - Pass

### CR-4 - The dashboard treats inbox items as normal todo tasks

Files changed:
- `dashboard/web/src/app/actions.ts`, `dashboard/web/src/app/graph.ts`, and the rebuilt bundle in `dashboard/app`, in f9bf5da

Problem:
The task drawer offered claim, hold and drop for inbox items. The dependency graph drew inbox items as nodes captioned "waits for" with nothing after it.

Fix:
- `offersFor` has an `isInbox` branch that offers only edit and assume. The drawer's state text already tells you to run `python tasks.py accept <id>`, merge or close.
- The graph layout leaves inbox items out, as BOARD.md and board.html do.

Checked: I rebuilt the bundle with the project's command (`cd dashboard/web && npm run build`, see `dashboard/README.md`). `git status` showed no change in `dashboard/app`, so the committed bundle matches the source.

Validation:
- `npm run build` (dashboard/web) - Pass, no diff in `dashboard/app`
- `python3 -I dashboard/test_dashboard.py` - Pass

### CR-5 - `propose` reports a persistent push failure as a lost race (BUSY)

Files changed:
- `tasks.py` (`cmd_propose`), in f9bf5da
- `tests/test_inbox.py`, in f9bf5da

Problem:
After 5 failed pushes that were not lost races, `propose` exited with the BUSY / "lost the push race" message, so runners would retry a remote that does not work.

Fix:
`propose` now calls `push_failed(...)` before the BUSY exit unless the last failure was a lost race, as `cmd_new` and `update()` do.

Checked: `test_propose_reports_a_failing_push_as_push_failure` points the push URL at a missing repo. The output contains `PUSH FAILED` and not "lost the push race".

Validation:
- `python3 -I tests/test_inbox.py` - Pass

### CR-6 - Deps on inbox or dropped items; triage merge into a dropped item

Files changed:
- `tasks.py` (`accept_fields`, `cmd_triage`), in f9bf5da
- `tests/test_inbox.py`, in f9bf5da

Problem:
`accept` and `triage accept` took deps on items that are in the inbox or dropped, so the accepted task could never become ready. `triage merge` proposed a dropped target that `merge` then refuses.

Fix:
- `accept_fields`, used by both `accept` and `triage accept`, refuses deps whose status is `inbox` or `dropped` with `REFUSED: dependency not on the plan: ...`.
- `triage merge` refuses a dropped target, with the same rule as `merge`.

Checked: `test_accept_and_triage_refuse_deps_off_the_plan`.

Validation:
- `python3 -I tests/test_inbox.py` - Pass

### CR-7 - `last_seen` never read, TRIAGE note parsing, missing race test, docstring

Files changed:
- `tasks.py` (TRIAGE note parsing in `cmd_inbox`, and occurrences start at 1 in `seen_again` and `merge`), in f9bf5da
- `tasks.py` (`parse_text` reads `last_seen`; `cmd_inbox` shows it), in f43b22c
- `tests/test_inbox.py`, in f9bf5da and f43b22c

Problem:
- `seen_again` wrote a `last_seen:` field that nothing read.
- The TRIAGE regex split a close reason at its first ` -- `.
- No test covered concurrent proposes with the same signature, or dedup onto a done item.
- The module docstring claimed dashboard coverage.

Fix:
- f9bf5da: the note is parsed by removing the stored proposal text plus ` -- ` from the start of the last TRIAGE line, so a reason that contains ` -- ` stays whole. An item without an `occurrences` field counts as seen once when the first duplicate arrives.
- f43b22c: `parse_text` reads `last_seen`. `tasks.py inbox` prints `seen Nx (last <timestamp>)` when an item has been seen again.
- f43b22c: new test `test_concurrent_proposes_of_one_signature_make_one_item`, run on both board layouts:
  - A second clone proposes S:1 as a2.
  - Its pre-push hook first lets the first clone propose S:1 as a1, so a2's push really loses the race.
  - The retry re-reads the board and records a DUPLICATE occurrence on a1, and a2 is never created.
- f43b22c: the docstring now says the tests cover the dashboard server's snapshot (`dashboard/server.py`, test `test_dashboard_snapshot_shows_inbox_items_apart`, added by the test-writer) and not the Angular UI.
- The done-item dedup test exists as `test_occurrence_on_done_item_does_not_extend_its_window` (see CR-2).

Validation:
- `python3 -I tests/test_inbox.py -k concurrent -k lists_most -v` - Pass (4 tests)
- `python3 -I tests/test_inbox.py` - Pass (69 tests)

## Not fixed

None.

## Validation summary

Focused tests:
- `python3 -I tests/test_inbox.py` - Pass, `Ran 69 tests ... OK`
- `python3 -I dashboard/test_dashboard.py` - Pass
- `npm run build` in `dashboard/web` - Pass; the bundle in `dashboard/app` did not change

Full test suite:
- Each Python suite listed in `.taskcheck` was run on its own with `python3 -I`, and each printed `OK`: test_agent_settings, test_board_branch, test_skip_touches, test_sync_merge, test_assumptions, test_done_gate, test_wip_backup, test_quality_gate, test_overbudget, test_chores, test_extras, test_chore_runner, test_board_limits, test_kinds, test_inbox.
- `bash tests/test_publish.sh` - Not run: the fixer's sandbox needs approval to run bash scripts.

Lint/type-check/build:
- Dashboard `npm run build` (includes the TypeScript compile) - Pass. The project has no Python lint step.

`.taskcheck`:
- Not run as a whole: `bash .taskcheck` needs approval in the fixer's sandbox. All its Python suites pass when run one by one (above). The parent worker must run `bash .taskcheck`, which also covers `tests/test_publish.sh`.

Remaining unresolved findings:
0

## Final status

All validated findings fixed. The focused tests and every Python suite in `.taskcheck` pass. The parent worker still has to run `bash .taskcheck` as a whole, including `tests/test_publish.sh`.
