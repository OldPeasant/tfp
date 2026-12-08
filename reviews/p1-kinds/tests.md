# Test Report

Date: 2026-12-08

Task: p1-kinds (Work item kinds)

Scope: `git diff 888536d11bb4dfb23ea372e35b8644012bad4c0e..692ebaeb1310066ea1122fb777af71b066e0bd49` on branch `main`. The parent supplied the base (888536d) and the task commits: 6c99330, 0db21ef, 9276eaa (assume), c48bc22, 139c1f4, 692ebae. Production files in scope: `tasks.py`, `board.py`, `templates/kinds/*.md` (7 new files), `dashboard/web/src/app/{store,board,drawer}.ts`, `dashboard/web/src/styles.css`. Excluded: the rebuilt bundle `dashboard/app/*` (generated build output), `tasks/p1-kinds.md` (board data), and `.taskcheck` (configuration only; it adds `tests/test_kinds.py` to the list). Uncommitted inputs at measurement time were only my two test files (hashes below).

Requirements:
- Acceptance criteria and recorded assumptions in `tasks/p1-kinds.md`
- AGENTS.md (task protocol, quality gate, Evidence)
- The parent worker's instructions
- The repo has no `SPEC.md`, `docs/ARCHITECTURE.md` or `docs/QUALITY.md`

## Test files changed

- `tests/test_kinds.py` (uncommitted, +109 lines, 10 new tests; the file now has 24)
- `dashboard/test_dashboard.py` (uncommitted, +10 lines, 1 new test and 1 new assertion)

## Tests added or updated

Count: 11 new tests and 1 updated test. No existing assertion was weakened, removed or skipped.

New in `tests/test_kinds.py` (class `Kinds`):
- `test_kind_value_is_trimmed_and_case_sensitive`: `--kind " bug "` writes `kind: bug`. `--chore --kind " chore "` is accepted. `--kind Bug` is refused and writes no file.
- `test_refusal_messages_name_the_valid_kinds`: the refusal lists all 7 kinds, and the `--chore`/`--kind bug` conflict says why it was refused.
- `test_empty_kind_line_means_feature`: a file with an empty `kind:` line passes `check` and is listed as `feature`.
- `test_every_kind_passes_check`: a board with one task of each of the 7 kinds passes `check` with `ok`.
- `test_templates_next_to_tasks_py_when_project_has_none`: runs `tasks.py` from a separate directory, with TASKS_ROOT pointing at a project that has no `templates/`. This covers:
  - lookup order: the templates next to `tasks.py` are used when the project has none;
  - the project's own template wins over the one next to `tasks.py`;
  - a template without a final newline gets one;
  - a kind missing from the project falls through to the one next to `tasks.py`, not to the empty skeleton.

  The existing `test_project_template_overrides` could not tell ROOT from the script directory, because both were the same directory.
- `test_list_kind_combines_with_status_and_hides_empty_chores`: `--kind` combined with `--status`. No Chores section appears when the filter has no chores. `list --kind chore` shows no required tasks, but still prints `required done:` for the whole board.
- `test_status_kind_header_and_chore_has_no_kind_suffix`: `status --kind bug` prints `kind bug: 1 of 4 tasks` first. Features and chores get no `(kind)` suffix, and `status --kind chore` shows only chores.
- `test_graph_kind_filter_drops_edges_to_hidden_tasks_but_not_board_html`: `graph --kind incident` drops the hidden feature's node and its `f1 --> i1` edge from BOARD.md, while board.html still lists every task (recorded assumption 3). board.html labels `bug` but never `feature` or `chore`.
- `test_board_html_escapes_unknown_kind`: a hostile `kind:` value (a quote, a closing bracket and a script tag) is HTML-escaped in both the class attribute and the label of board.html.
- `test_split_of_feature_writes_no_kind_and_chore_stays_chore`: splitting a feature writes no `kind:` line, and splitting a chore keeps `kind: chore`. The existing test covered only `bug`.

New or updated in `dashboard/test_dashboard.py`:
- New `TaskEdit.test_edit_refuses_unknown_kind_and_keeps_a_known_one`: the dashboard's task editor (`taskedit.py`) refuses `kind: epic` with "unknown kind 'epic'" and pushes nothing. It accepts and pushes `kind: bug` (recorded assumption 3).
- Updated `Server.test_state`: also asserts that `/api/state` sends `kind: "feature"` for a task without a `kind:` line. This is the field the Angular kind filter reads.

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1a: `kind:` front matter with the phase 1 kinds; `new --kind K` | `test_new_writes_kind_and_its_template`, `test_every_kind_has_a_template_with_criteria`, `test_every_kind_passes_check`, `test_kind_value_is_trimmed_and_case_sensitive` | `python3 -I tests/test_kinds.py` | Pass |
| AC1b: `--chore` stays as an alias | `test_chore_flag_is_an_alias`, `test_refusal_messages_name_the_valid_kinds`, `test_kind_value_is_trimmed_and_case_sensitive`; regression: all of `tests/test_chores.py` | `python3 -I tests/test_kinds.py`; `python3 -I tests/test_chores.py` | Pass |
| AC1c: unknown kinds are refused (new, list/status/graph filters, check, dashboard edits) | `test_unknown_kind_refused`, `test_unknown_kind_in_a_file_is_a_problem`, `test_refusal_messages_name_the_valid_kinds`, `TaskEdit.test_edit_refuses_unknown_kind_and_keeps_a_known_one` | `python3 -I tests/test_kinds.py`; `python3 -I dashboard/test_dashboard.py` | Pass |
| AC1d: a missing kind means `feature` | `test_missing_kind_means_feature`, `test_empty_kind_line_means_feature`, `test_default_kind_is_feature`, `test_board_reader_has_kind`, `Server.test_state` | both commands above | Pass |
| AC2: `list` shows and filters the kind | `test_list_shows_and_filters_kind`, `test_list_kind_combines_with_status_and_hides_empty_chores` | `python3 -I tests/test_kinds.py` | Pass |
| AC2: `status` shows and filters the kind | `test_status_shows_and_filters_kind`, `test_status_kind_header_and_chore_has_no_kind_suffix` | `python3 -I tests/test_kinds.py` | Pass |
| AC2: `BOARD.md` (and board.html) shows and filters the kind | `test_graph_shows_and_filters_kind`, `test_graph_kind_filter_drops_edges_to_hidden_tasks_but_not_board_html`, `test_board_html_escapes_unknown_kind` | `python3 -I tests/test_kinds.py` | Pass |
| AC2: dashboard data carries the kind | `test_board_reader_has_kind`, `Server.test_state` (`kind` in `/api/state`) | `python3 -I tests/test_kinds.py`; `python3 -I dashboard/test_dashboard.py` | Pass |
| AC2: the dashboard UI shows the kind (card tag, drawer) and filters by it (select) | none | none | Not run: no Angular unit-test or browser test setup exists in the repo. `board.ts`, `drawer.ts` and `store.ts` are untested. Needs a manual or browser check by the parent. |
| AC3: per-kind templates as starting criteria (investigation: finding with evidence; incident: follow-up items) | `test_new_writes_kind_and_its_template`, `test_every_kind_has_a_template_with_criteria`, `test_template_fallback_without_templates`, `test_project_template_overrides`, `test_templates_next_to_tasks_py_when_project_has_none` | `python3 -I tests/test_kinds.py` | Pass |
| Split keeps the kind | `test_split_keeps_kind`, `test_split_of_feature_writes_no_kind_and_chore_stays_chore` | `python3 -I tests/test_kinds.py` | Pass |
| No regression in neighbouring suites | `tests/test_chores.py` (18), `tests/test_board_branch.py` (49), the whole `.taskcheck` | each file with `python3 -I`; `sh .taskcheck` | Pass |

## Focused test execution

Command:

`python3 -I tests/test_kinds.py` -> `Ran 24 tests ... OK`
`python3 -I dashboard/test_dashboard.py` -> `Ran 14 tests ... OK`. It also prints ResourceWarnings about an unclosed file and socket from `dashboard/server.py` and the test HTTP client. These are not failures, and they do not come from the kind changes.

Result:

Pass

## Full test execution

Command:

`python3 -I tests/test_chores.py` -> `Ran 18 tests ... OK`
`python3 -I tests/test_board_branch.py` -> `Ran 49 tests ... OK`

Result:

Pass

## .taskcheck

Result:

Pass. I ran `sh .taskcheck` from the repo root on HEAD 692ebae plus my uncommitted test changes. It exited 0 and printed `TASKCHECK_PASS`, finishing around 2026-12-08T07:37Z. The sandbox denied the first attempt, `bash .taskcheck` wrapped with `time`/`date`, so no exact start time was recorded. `dashboard/test_dashboard.py` is not part of `.taskcheck`; I ran it separately above.

## Bugs found

None. No test exposed a production defect.

Observation, not a defect against the criteria: `new --kind ""` (or whitespace only) is treated as "no kind given" and silently writes a feature, where a refusal might be expected. The criteria do not cover it, so I added no test. The parent can decide whether this matters.

## Coverage

Status: unavailable. The project has no coverage tooling configured: `python3 -m coverage --version` gives `No module named coverage`, and there is no coverage config or command in the repo. Installing tooling or writing an ad-hoc tracer is outside my authority. The tests also run `tasks.py` as a subprocess from temporary copies, so in-process stdlib `trace` would not see that code without new harness setup.

Metric: whole-file coverage of task-changed production files was not measured.
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: p1-kinds; base 888536d11bb4dfb23ea372e35b8644012bad4c0e (from the parent); HEAD 692ebaeb1310066ea1122fb777af71b066e0bd49; commits from `git log 888536d..HEAD`, all of them p1-kinds commits.
- Source/test snapshot identifier (including uncommitted inputs): HEAD 692ebae plus `tests/test_kinds.py` sha256 3f355788d7b032f3dbcbfdf6a8eae2df099ef195ffc274884440d64e8de1f455 and `dashboard/test_dashboard.py` sha256 0962e749ed11f2381a589511da607e1ca38b7398c1fbd617992d19c122e497bb.
- Exact included files; renamed/deleted/excluded files and reasons: in scope are `tasks.py`, `board.py`, `templates/kinds/{bug,chore,feature,incident,infra,investigation,proposal}.md`, `dashboard/web/src/app/{board,drawer,store}.ts` and `dashboard/web/src/styles.css`. Excluded: `dashboard/app/*` (generated bundle, including the deleted `main-AGAXBZRZ.js` and the renamed styles css), `tasks/p1-kinds.md` and `.taskcheck`.
- Provider/version, command, working directory, and test selection: none available (see Status).
- Run start/completion time and exit status: N/A
- Generated report paths and report hashes/run identifier: N/A
- Evidence outputs are fresh and inputs stayed unchanged: N/A. No coverage output exists.
- Final run after latest test additions and production fixes: N/A for coverage. The test runs above are on the final test files, and production code was not changed.

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `tasks.py` | N/A (not measured) | N/A | N/A | N/A |
| `board.py` | N/A (not measured) | N/A | N/A | N/A |
| `dashboard/web/src/app/*.ts` | N/A (no TS test setup) | N/A | N/A | N/A |

Without a coverage tool, here is a manual review of the changed behaviour against the tests. It is not a coverage measurement.

| File and location | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `tasks.py` `new_kind` (all branches: alias, conflict, trim, unknown) | AC1 | Exercised by `test_chore_flag_is_an_alias`, `test_kind_value_is_trimmed_and_case_sensitive`, `test_unknown_kind_refused` |
| `tasks.py` `kind_template` (project dir, next to tasks.py, no final newline, skeleton) | AC3 | Exercised. The script-directory branch and the newline branch were added in `test_templates_next_to_tasks_py_when_project_has_none` |
| `tasks.py` `kind_filter`, `cmd_list`/`cmd_status`/`cmd_graph` kind paths | AC2 | Exercised by the list/status/graph tests, including the edge filtering and the status header |
| `tasks.py` `problems()` unknown kind; `parse_text` default | AC1 | Exercised by `test_unknown_kind_in_a_file_is_a_problem`, `test_missing_kind_means_feature`, `test_empty_kind_line_means_feature` |
| `tasks.py` `cmd_split` kind line | Split keeps kind | Exercised for bug, feature and chore |
| `board.py` render kind label | AC2 (board.html) | Exercised, including escaping |
| `dashboard/web/src/app/board.ts` kind select and `kindCounts`, card tag; `drawer.ts` Kind row; `store.ts` `kindOf`/`KINDS` | AC2 (dashboard UI) | Not tested: there is no Angular unit-test or e2e setup. The data contract the UI reads (`kind` in `/api/state`) is covered by `Server.test_state` |

## Unable to test

- The dashboard UI (Angular): the kind filter select and its counts, the kind tag on cards and the Kind row in the drawer. The repo has no Angular unit-test runner and no browser test setup. Follow-up: the parent should check this manually in a browser (`dashboard/server.py` with the built `dashboard/app`), or record it with `verify --skip` plus an assumption.
- Task-scoped coverage: no coverage tooling is configured (see Coverage).

## Summary

Tests added and all validation passed. No production defects were found. The parent still needs to check the dashboard UI part of AC2 in a browser, and coverage could not be measured because no coverage tooling is configured.
