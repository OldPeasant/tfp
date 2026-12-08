# Test Report

Date: 2026-12-08

Task: p1-archive - Archive of finished items

Scope: task base e00452e8b0a774067b1cf693065bcedd8be4dd65 .. HEAD 50f2ac6a9e12c4743facc57612d958c53c8f7ddb
(task commits 8b79f77, 50f2ac6, as given by the parent worker; checked with `git log e00452e..HEAD` and
`git diff --stat e00452e..HEAD`). Production files in scope: tasks.py, board.py, dashboard/server.py,
dashboard/taskedit.py. Excluded: README.md, AGENTS.md (docs), .taskcheck (check list only).
Uncommitted input at measurement: tests/test_archive.py only (sha256
1135297bb0f7dbe5530c7941d7b330fd4e6194d764b1e493c0d0eb3e6af9b2aa); no production file modified.

Requirements:
- Acceptance criteria of p1-archive (`python tasks.py show p1-archive`) and its recorded assumptions
  (.taskarchive / TASK_ARCHIVE_DAYS, archived items read-only, ids stay taken, archived items hidden
  from list/status/graph/board.html/dashboard).
- Parent worker's list of gaps to cover.
- Conventions of tests/test_archive.py (temp bare remote, tasks.py run as a subprocess).
- No SPEC.md or docs/ARCHITECTURE.md exists in this repository.

## Test files changed

- `tests/test_archive.py` (new class `ArchivedDepsElsewhere`, 14 tests; existing tests unchanged)

## Tests added or updated

Count: 14 added, 0 changed

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1: old done/dropped items move to tasks/archive/<yyyy>/ via `archive` (main and `board`) | existing `Archive.test_unmigrated`, `Archive.test_migrated`, `test_setting_file_env_and_bad_value`, `test_env_overrides_file`, `test_closed_time_from_commit_when_no_closed_at`, `test_unreviewed_assumptions_keep_an_item` | `python3 -I tests/test_archive.py` | Pass |
| AC1: automatically on `done` | existing `test_claim_and_done_with_archived_dep`, `test_done_archives_with_default_days`; new `test_done_of_a_chore_archives_too` (done_chore path) | `python3 -I tests/test_archive.py` | Pass |
| AC1: concurrent archives lose no file and archive nothing twice (also with a concurrent `new`) | new `test_race_unmigrated`, `test_race_migrated` | `python3 -I tests/test_archive.py` (and the two run 3 more times separately) | Pass (4/4 runs) |
| AC2: deps on archived items resolve as done (split) and archived ids stay taken | new `test_split_unmigrated`, `test_split_migrated` | `python3 -I tests/test_archive.py` | Pass |
| AC2: deps on archived items resolve (accept / triage), unknown ids still refused | new `test_accept_unmigrated`, `test_accept_migrated` | `python3 -I tests/test_archive.py` | Pass |
| AC2: taskedit.py --create refuses an archived id (loaded or not), refuses editing an archived item, accepts an archived dep | new `test_taskedit_unmigrated`, `test_taskedit_migrated` | `python3 -I tests/test_archive.py` | Pass |
| AC2: BOARD.md / board.html / board.py tasks_at(): archived items not shown, dep on one shown as done | new `test_board_html_unmigrated`, `test_board_html_migrated` | `python3 -I tests/test_archive.py` | Pass |
| AC2: dashboard snapshot hides archived items, dependent stays ready, no problems | new `test_dashboard_snapshot_hides_archived_items` | `python3 -I tests/test_archive.py` | Pass |
| AC2: `list --all` includes the archive, `list` doesn't | existing `Archive.test_unmigrated/test_migrated` | `python3 -I tests/test_archive.py` | Pass |
| Assumption: `assumptions --all` includes archived (reviewed) items, default doesn't | new `test_assumptions_all_unmigrated`, `test_assumptions_all_migrated` | `python3 -I tests/test_archive.py` | Pass |
| `show` of an archived item no dep names | new `test_show_of_an_archived_item_no_dep_names` | `python3 -I tests/test_archive.py` | Pass |
| AC3: `next` with 2000 archived items no slower than with an empty archive | existing `Timing.test_unmigrated`, `Timing.test_migrated` | `python3 -I tests/test_archive.py` | Pass (last run: migrated 88 ms empty vs 93 ms full; unmigrated 83 ms vs 82 ms, median of 7) |

## Focused test execution

Command:

`python3 -I tests/test_archive.py ArchivedDepsElsewhere`, then `python3 -I tests/test_archive.py`

Result:

Pass (25 tests, OK, about 33 s)

## Full test execution

Command:

`bash .taskcheck` (runs every tests/test_*.py and tests/test_publish.sh)

Result:

Not run: the sandbox denied permission to run `.taskcheck` for this helper. Only tests/test_archive.py was
changed; the parent worker must run `.taskcheck`.

## .taskcheck

Result:

Not run (permission denied in this helper session; see above).

## Bugs found

No production defect that violates an acceptance criterion was found. All new tests pass.

Observation (not a failing test, Low, for the parent to decide):

### `check` suggests `undrop` for a dep on an archived dropped item

Finding ID:

`TW-1`

Test:

`test_split_unmigrated` / `test_split_migrated` (exercise the path; they assert the orphan is reported, not the hint text)

Production source:

`tasks.py` `problems()` (orphan message "edit its deps, drop it too, or undrop <id>")

Requirement:

Task assumption: archived items are read-only (`update()` refuses them, e.g. undrop).

Expected behavior:

The hint for a dep on an archived dropped item names only actions that work.

Actual behavior:

`check` prints "part-a: depends on dropped 'old-dropped': edit its deps, drop it too, or undrop old-dropped",
but `undrop old-dropped` is refused because the item is archived.

Severity:

Low

Fix required:

`No` - message wording only; parent decides whether it is in scope.

Note: `split` (and pre-existing behavior for dropped items on the board) accepts a subtask dep on a dropped
item, which then makes `check` fail; this is not specific to the archive.

## Coverage

Status: unavailable - the project has no coverage tooling configured (no coverage config, no coverage
command in .taskcheck; installing one is outside this helper's authority).

Metric: whole-file coverage of task-changed production files: not measured.
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: p1-archive, base e00452e8b0a774067b1cf693065bcedd8be4dd65, HEAD 50f2ac6a9e12c4743facc57612d958c53c8f7ddb, commits 8b79f77 and 50f2ac6 (given by the parent, confirmed with git log/diff)
- Source/test snapshot identifier (including uncommitted inputs): HEAD 50f2ac6 + tests/test_archive.py sha256 1135297bb0f7dbe5530c7941d7b330fd4e6194d764b1e493c0d0eb3e6af9b2aa
- Exact included files; renamed/deleted/excluded files and reasons: tasks.py, board.py, dashboard/server.py, dashboard/taskedit.py; README.md, AGENTS.md, .taskcheck excluded (docs/config)
- Provider/version, command, working directory, and test selection: none (no provider configured)
- Run start/completion time and exit status: N/A
- Generated report paths and report hashes/run identifier: N/A
- Evidence outputs are fresh and inputs stayed unchanged: N/A
- Final run after latest test additions and production fixes: N/A (no coverage run; the test run above is on the final test file)

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `tasks.py` | N/A | N/A | N/A | N/A |
| `board.py` | N/A | N/A | N/A | N/A |
| `dashboard/server.py` | N/A | N/A | N/A | N/A |
| `dashboard/taskedit.py` | N/A | N/A | N/A | N/A |

Significant untested paths, found by reading the diff (no coverage numbers):

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `tasks.py` `archive_board()` refused-push branch and BUSY after 5 lost races | error path: remote refuses the push | not tested; needs a remote hook; existing push-failure tests cover the shared publish helpers |
| `tasks.py` `auto_archive()` exception branch ("archiving skipped") | done must stand when archiving fails | not tested; would need a failing git op after a successful done. Medium-value follow-up |
| `tasks.py` `publish_files()` no-upstream branch (local commit) | archive in a clone without remote | not tested; low risk |
| `tasks.py` `archive_days()` odd values ("nan", "inf", indented "# comment" line in .taskarchive) | setting validation | not tested; "nan" is accepted and archives nothing (prints "nan days"); low risk |
| `tasks.py` `read_blobs()` with non-UTF-8 content | robustness | not tested; decodes with "replace" |

## Unable to test

- `.taskcheck` / full suite: permission to run it was denied in this session; needs the parent to run it.
- Coverage: no tooling configured.

## Summary

Tests added; all tests in tests/test_archive.py pass (25/25). No production defects against the
acceptance criteria were found; one Low wording observation (TW-1). The full suite (`.taskcheck`) was not
run here and must be run by the parent worker.
