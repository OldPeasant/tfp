# Test Report

Date: 2026-12-08

Task: p1-archive - Archive of finished items

Scope: task base b1280aa00d81abe676517d7083b258d8068f5d62 .. HEAD 9161ccdca8483ccefd9c155335eba46ea8d9fc1e
(task commits d0ddd31, 64a2e01, 5462f62, 4ff0b6b, 9161ccd; checked with `git log b1280aa..HEAD` and
`git diff --stat b1280aa..HEAD`). Production files in scope: tasks.py, board.py, scan.py,
dashboard/server.py, dashboard/taskedit.py, dashboard/web/src/app/store.ts and agents.ts. Excluded:
README.md, AGENTS.md (docs), .taskcheck (check list only), reviews/. Working tree clean at measurement
(no uncommitted inputs); tests/test_archive.py sha256
41335616497ecf30f3901685e552d9e6599793e86bc95e2884975500229c18ee.

Requirements:
- Acceptance criteria and recorded assumptions of p1-archive (`python tasks.py show p1-archive`).
- Review findings CR-1..CR-4 (reviews/p1-archive/review.md) and TW-1 of the previous test report.
- Conventions of tests/test_archive.py (temp bare remote, tasks.py run as a subprocess).
- No SPEC.md or docs/ARCHITECTURE.md exists in this repository.

## Test files changed

- `tests/test_archive.py`: no change in this pass. The fix commit 4ff0b6b/9161ccd already added the tests for
  CR-1..CR-4 (checked by reading them and by running them); I found no uncovered review fix that needed more tests.

## Tests added or updated

Count: 0 added in this pass (34 tests in the file, 9 of them added with the review fixes)

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1: old done/dropped items move to tasks/archive/<yyyy>/ via `archive` (main and `board`); setting file/env/default | `Archive.test_unmigrated`, `test_migrated`, `test_setting_file_env_and_bad_value`, `test_env_overrides_file`, `test_closed_time_from_commit_when_no_closed_at`, `test_unreviewed_assumptions_keep_an_item` | `python3 -I tests/test_archive.py` | Pass |
| AC1: automatically on `done` (also chores) | `test_claim_and_done_with_archived_dep`, `test_done_archives_with_default_days`, `test_done_of_a_chore_archives_too` | same | Pass |
| AC1: concurrent archives lose nothing | `test_race_unmigrated`, `test_race_migrated` | same | Pass |
| AC2: deps on archived items resolve (claim, split, accept/triage, taskedit, board.html) | `test_claim_and_done_with_archived_dep`, `test_split_*`, `test_accept_*`, `test_taskedit_*`, `test_board_html_*` | same | Pass |
| AC2: `list --all` includes archive, `list` doesn't | `Archive.test_unmigrated/test_migrated` | same | Pass |
| CR-1: `propose` refuses an archived id (loaded or not), scan import picks a free id, archive never overwrites an archived file (same or other year) | `test_propose_*`, `test_scan_*`, `test_never_overwrites_*` | same | Pass |
| CR-2: heartbeat on an archived id: owner gets `DONE`, another agent gets `LOST <id> archived` (TASK_ARCHIVE_DAYS=0) | `test_claim_and_done_with_archived_dep` (asserts both heartbeat outputs) | same | Pass |
| CR-3: dashboard snapshot sends archived dep items flagged `archived`, levels normalised to start at 0, overview counts ignore archived, no problems | `test_dashboard_snapshot_sends_archived_deps`, `test_dashboard_levels_and_overview_without_archived` | same | Pass |
| CR-3 (TypeScript side: `store.tasks` filters archived, `byId` keeps them; agents view uses `store.tasks()`) | none | n/a | Not run: no frontend test runner or node tooling was exercised; only the Python server side is tested |
| CR-4: `merge`/`triage merge` into an archived item (loaded or not) refused, no traceback, board unchanged | `test_merge_*` | same | Pass |
| Assumption: `assumptions --all` includes archived items; `show` of an archived item | `test_assumptions_all_*`, `test_show_of_an_archived_item_no_dep_names` | same | Pass |
| AC3: `next` with 2000 archived items no slower than with empty archive | `Timing.test_unmigrated`, `Timing.test_migrated` | same | Pass (migrated 87 ms empty vs 96 ms with 2000 archived; unmigrated 81 ms vs 84 ms; median of 7) |

## Focused test execution

Command:

`python3 -I tests/test_archive.py` (working directory: repository root, HEAD 9161ccd)

Result:

Pass (Ran 34 tests in 44.2 s, OK, exit 0)

## Full test execution

Command:

`bash .taskcheck`

Result:

Not run: the sandbox denied permission to run it for this helper, so the other tests/test_*.py files were not
run in this pass. The parent worker must run `.taskcheck`.

## .taskcheck

Result:

Not run (permission denied; see above).

## Bugs found

No production defect was found in this pass; every test passes.

Carried over, Low, no fix required: TW-1 from the previous report (the `check` hint for a dep on an archived
dropped item names `undrop`, which is refused for archived items). The fix commit changed that message to
"depends on dropped '<id>' (archived): edit its deps or drop it too", so TW-1 is resolved.

## Coverage

Status: unavailable - the project has no coverage tooling configured (the `coverage` module is not installed,
no coverage config, and no coverage command in .taskcheck; installing one is outside this helper's authority).

Metric: whole-file coverage of task-changed production files: not measured.
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: p1-archive, base b1280aa00d81abe676517d7083b258d8068f5d62, HEAD 9161ccdca8483ccefd9c155335eba46ea8d9fc1e, commits from `git log b1280aa..HEAD`
- Source/test snapshot identifier: clean working tree at HEAD 9161ccd; tests/test_archive.py sha256 41335616497ecf30f3901685e552d9e6599793e86bc95e2884975500229c18ee
- Included files: tasks.py, board.py, scan.py, dashboard/server.py, dashboard/taskedit.py, dashboard/web/src/app/store.ts, agents.ts; excluded: docs, .taskcheck, reviews/
- Provider, command, test selection: none (no provider configured)
- Run start/completion time and exit status: N/A
- Generated report paths and hashes: N/A
- Final run after latest test additions and production fixes: the test run above is on the final code (HEAD 9161ccd), but it is not a coverage run

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `tasks.py` | N/A | N/A | N/A | N/A |
| `board.py` | N/A | N/A | N/A | N/A |
| `scan.py` | N/A | N/A | N/A | N/A |
| `dashboard/server.py` | N/A | N/A | N/A | N/A |
| `dashboard/taskedit.py` | N/A | N/A | N/A | N/A |

Significant untested paths, found by reading the diff (no coverage numbers):

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `tasks.py` `archive_board()` refused-push branch and BUSY after 5 lost races | error path: remote refuses the push | not tested; needs a remote hook; shared publish helpers have push-failure tests elsewhere |
| `tasks.py` `auto_archive()` exception branch ("archiving skipped") | `done` must stand when archiving fails | not tested; needs a failing git op after a successful done. Medium-value follow-up |
| `tasks.py` `publish_files()` no-upstream branch | archive in a clone without remote | not tested; low risk |
| `tasks.py` `archive_days()` odd values ("nan", "inf", indented comment line) | setting validation | not tested; low risk |
| `cmd_heartbeat` for an archived dropped item | runner behaviour | not tested; only the done case is asserted. Low risk |
| `dashboard/web/src/app/store.ts`, `agents.ts` | web app hides archived items but resolves deps by id | no frontend tests run here |

## Unable to test

- `.taskcheck` / full suite: permission denied for this helper; the parent must run it.
- Coverage: no tooling configured.
- Angular dashboard changes (store.ts, agents.ts): not exercised.

## Summary

Tests and the review fixes are covered: CR-1..CR-4 each have tests, and all 34 tests in tests/test_archive.py
pass at HEAD 9161ccd. No production defects found. Coverage is unavailable (no tooling), and `.taskcheck` was not
run here and must be run by the parent worker.
