# Test Report

Date: 2026-12-08

Task: board-docs-heredoc - Board docs: taskedit --create via heredoc; Chores section points to step 7

Scope: base 554db179a80c1e3a46b7ce33119ec99b7dfcee8f, task commit 5f884d95a0411a8fded2340ac5f85bdb73f2541d
(`git diff 554db179..5f884d9`). Measured working tree: branch main, HEAD 5b0763cf88fa745530f473173a831dff3e28e81d
(differs from 5f884d9 only in `tasks/board-docs-heredoc.md`, a board-only change), plus uncommitted test
additions from this run in `tests/test_board_docs.py` and `tests/test_board_branch.py`. Changed files in the
task: `AGENTS.md`, `README.md` (docs), `tests/test_board_docs.py`, `tests/test_board_branch.py` (tests),
`tasks/board-docs-heredoc.md` (board state, excluded). No production code changed.

Requirements:
- Task acceptance criteria (`python tasks.py show board-docs-heredoc`)
- Parent agent instructions (scope, commands to run)
- AGENTS.md (test conventions: `python3 -I tests/<file>.py`, `.taskcheck`)

## Test files changed

- `tests/test_board_docs.py`
- `tests/test_board_branch.py`

## Tests added or updated

Count: 2 (added in this run), on top of the 3 tests the task commit added or updated.

Already in the task commit (reviewed, adequate):
- `AgentFacingDocs.test_agents_md_step7_explains_new_on_a_migrated_board` (one assertion changed from the
  `/tmp` form to the heredoc form, plus `assertNotIn("/tmp/", step7)`)
- `AgentFacingDocs.test_agents_md_step7_heredoc_is_a_valid_task` (heredoc body parses with `taskedit.split_front`)
- `AgentFacingDocs.test_agents_md_chores_point_to_step7_on_a_migrated_board`
- `Migration.test_agents_md_step7_heredoc_run_by_bash_creates_the_task` (extracts the block from AGENTS.md,
  fills in placeholders, runs it through `bash -c` against a migrated test board, and checks the task on `board`
  and that the clone has no scratch file)

Added in this run:
- `HumanDocs.test_readme_creates_tasks_on_a_migrated_board_with_a_heredoc` (tests/test_board_docs.py):
  criterion 1 also names README, and no test checked it. Asserts the README "board on its own branch" section
  shows `python dashboard/taskedit.py <id> --create <<'EOF'` and points to AGENTS.md step 7, and that README
  has no `--create < /tmp/` anywhere. Not vacuous: the base README contained
  `taskedit.py <id> --create < /tmp/<id>.md` (visible in the task diff), which fails both assertions.
- `Migration.test_agents_md_step7_heredoc_with_kind_chore_creates_a_chore` (tests/test_board_branch.py):
  the new Chores text tells agents on a migrated board to use step 7 with `kind: chore`. This test runs the
  AGENTS.md step 7 heredoc through bash with `kind: chore` added and checks that `board` gets a todo task with
  `kind: chore` that another clone can read with `tasks.py show`.

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| 1. AGENTS.md step 7 / README show `taskedit.py <id> --create <<'EOF' ... EOF` (no scratch file) | `test_agents_md_step7_explains_new_on_a_migrated_board`, `test_agents_md_step7_heredoc_is_a_valid_task`, `test_readme_creates_tasks_on_a_migrated_board_with_a_heredoc`, `Migration.test_agents_md_step7_heredoc_run_by_bash_creates_the_task` | `python3 -I tests/test_board_docs.py`; `python3 -I tests/test_board_branch.py` | Pass |
| 2. Chores section points to step 7 for migrated boards; test_board_docs updated | `test_agents_md_chores_point_to_step7_on_a_migrated_board`, `Migration.test_agents_md_step7_heredoc_with_kind_chore_creates_a_chore` | same | Pass |
| 3. Behaviour unchanged: existing tests pass without changes to what they assert | whole of `tests/test_board_docs.py` (17 tests) and `tests/test_board_branch.py` (52 tests); the only changed existing assertion is the step 7 `/tmp` one, which criterion 2 requires (recorded by the worker as an ASSUMPTION) | same | Pass |
| 4. A bug a new test reveals is filed as its own task | No bug found | n/a | Not testable (process criterion; nothing to file) |

## Focused test execution

Command:

`python3 -I tests/test_board_docs.py`
`python3 -I tests/test_board_branch.py Migration.test_agents_md_step7_heredoc_run_by_bash_creates_the_task Migration.test_agents_md_step7_heredoc_with_kind_chore_creates_a_chore Migration.test_taskedit_create_puts_a_complete_task_on_board_in_one_push`

Result:

Pass (17 tests OK; 3 tests OK)

## Full test execution

Command:

`python3 -I tests/test_board_branch.py`

Result:

Pass (52 tests OK in 78.8 s). The rest of the suite was not run by this helper; see `.taskcheck`.

## .taskcheck

Result:

Not run: the sandbox denied running `.taskcheck` from this helper. The parent worker must run it (and `done` runs it).

## Bugs found

None.

Observations (not defects, no fix required):
- The step 7 heredoc is indented by 3 spaces inside a Markdown list item. Both bash-based tests strip that
  indentation before running it, as rendered Markdown does. Copied with the indentation from the raw file,
  the `   EOF` line would not close a `<<'EOF'` heredoc. Agents normally copy the command without the
  list indentation, so this is low risk. Note it if the docs are touched again.
- The docstring of `Migration.test_taskedit_create_puts_a_complete_task_on_board_in_one_push` still mentions
  `< /tmp/<id>.md`. The test itself feeds stdin directly, so the wording is outdated but harmless. It was left
  unchanged to keep pre-existing tests untouched.

## Coverage

Status: not applicable. The task changes only documentation (`AGENTS.md`, `README.md`) and tests. No
production source file is in the task coverage scope, and the project has no coverage tooling configured
for docs or for these Python scripts (none appears in `.taskcheck`). This is not a 100% claim.

Metric: whole-file coverage of task-changed production files: N/A (no production files in scope).
Changed-line coverage: not measured (no production lines changed).

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: board-docs-heredoc;
  base 554db179a80c1e3a46b7ce33119ec99b7dfcee8f; task commit 5f884d95a0411a8fded2340ac5f85bdb73f2541d (from the
  parent); measured HEAD 5b0763cf88fa745530f473173a831dff3e28e81d.
- Source/test snapshot identifier (including uncommitted inputs): HEAD 5b0763c plus uncommitted edits to
  `tests/test_board_docs.py` and `tests/test_board_branch.py` (the two tests added above).
- Exact included files; renamed/deleted/excluded files and reasons: none included. `AGENTS.md` and `README.md`
  are docs, and the two test files are tests. They are checked by the text and bash tests above, not by coverage.
- Provider/version, command, working directory, and test selection: N/A (no coverage provider configured).
- Run start/completion time and exit status: N/A.
- Generated report paths and report hashes/run identifier: N/A.
- Evidence outputs are fresh and inputs stayed unchanged: N/A.
- Final run after latest test additions and production fixes: yes. The tests above ran after the additions,
  and there were no production fixes.

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| (no production files in scope) | N/A | N/A | N/A | N/A |

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| N/A | N/A | Docs-only task |

## Unable to test

- `.taskcheck` could not be run from this helper (sandbox denial). Follow-up: the parent worker runs it.
- Criterion 4 is a process rule, not testable behaviour. No bug was found, so nothing needed filing.

## Summary

Tests added and all validation passed (`.taskcheck` was not run by this helper and is left to the parent worker).
