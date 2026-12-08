# Test Report

Date: 2026-12-08

Task: board-docs-heredoc - Board docs: taskedit --create via heredoc; Chores section points to step 7 (round 2, final code)

Scope: base 554db179a80c1e3a46b7ce33119ec99b7dfcee8f to HEAD bb84ead (`git diff 554db179..bb84ead`), branch main.
Task commits: 5b0763c (implementation), bbe0b42 (round-1 tests and reports, review), bb84ead (fixes: CR-1 Chores
bug-bullet pointer, step-7 heredoc fenced block moved to column 0, outdated docstring). Changed files: `AGENTS.md`,
`README.md` (docs), `tests/test_board_docs.py`, `tests/test_board_branch.py` (tests), `reviews/board-docs-heredoc/*`
(reports). No production code changed. Measured working tree: HEAD bb84ead plus one uncommitted test added in this
round to `tests/test_board_docs.py`.

Requirements:
- Task acceptance criteria (`python tasks.py show board-docs-heredoc`)
- reviews/board-docs-heredoc/review.md (CR-1) and fixes.md
- Parent agent instructions (scope, suites to run)
- AGENTS.md (test conventions: `python3 -I tests/<file>.py`)

## Test files changed

- `tests/test_board_docs.py` (this round)
- `tests/test_board_branch.py` (round 1 and fixer, reviewed this round, unchanged by me)

## Tests added or updated

Count: 1 added in this round.

- `AgentFacingDocs.test_agents_md_chores_bullets_that_file_tasks_name_the_migrated_board_route`
  (tests/test_board_docs.py): pins the CR-1 fix. It finds every Chores bullet that tells an agent to file a task with
  `new` (the "A new test reveals a bug?" bullet and the "While on a required task" bullet) and requires each to name
  "step 7's `taskedit.py --create` on a migrated board". Not vacuous: the same check against the pre-fix
  `AGENTS.md` from bbe0b42 gives `[False, True]`, so the bug bullet fails it. That check was run in memory, without
  changing files.

Reviewed this round, adequate for the final code:
- The fixer's changes to `Migration.test_agents_md_step7_heredoc_run_by_bash_creates_the_task` and
  `..._with_kind_chore_creates_a_chore` now extract the fenced block anchored at column 0 (`^```\n...EOF\n```$`) and
  run it verbatim through `bash -c`, with no indentation stripped. This closes the round-1 observation that the
  indented `   EOF` would not end the heredoc when copied from the raw file.
- `AgentFacingDocs.test_agents_md_step7_heredoc_is_a_valid_task` matches `\nEOF\n` at column 0, so it also
  requires a working closing delimiter.
- The `Migration.test_taskedit_create_puts_a_complete_task_on_board_in_one_push` docstring no longer mentions
  `/tmp`. Only the docstring changed, not the assertions.

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| 1. AGENTS.md step 7 / README show `taskedit.py <id> --create <<'EOF' ... EOF` (no scratch file) | `test_agents_md_step7_explains_new_on_a_migrated_board`, `test_agents_md_step7_heredoc_is_a_valid_task`, `test_readme_creates_tasks_on_a_migrated_board_with_a_heredoc`, `Migration.test_agents_md_step7_heredoc_run_by_bash_creates_the_task` | `python3 -I tests/test_board_docs.py`; `python3 -I tests/test_board_branch.py` | Pass |
| 2. Chores section points to step 7 for migrated boards; test_board_docs updated | `test_agents_md_chores_point_to_step7_on_a_migrated_board`, `test_agents_md_chores_bullets_that_file_tasks_name_the_migrated_board_route` (CR-1), `Migration.test_agents_md_step7_heredoc_with_kind_chore_creates_a_chore` | same | Pass |
| 3. Behaviour unchanged: existing tests pass without changes to what they assert | `tests/test_board_docs.py` (18), `tests/test_board_branch.py` (52), `tests/test_kinds.py` (25), `tests/test_extras.py` (33), `tests/test_sync_merge.py` (4). The only changed existing assertion is the step 7 `/tmp` one, which criterion 2 requires (recorded by the worker as an ASSUMPTION). | `python3 -I tests/<file>.py` for each | Pass |
| 4. A bug a new test reveals is filed as its own task | No bug found | n/a | Not testable (process criterion; nothing to file) |

## Focused test execution

Command:

`python3 -I tests/test_board_docs.py`

Result:

Pass (Ran 18 tests, OK)

## Full test execution

Commands (from the repo root, final code bb84ead plus this round's test addition):

- `python3 -I tests/test_board_branch.py` -> Pass (Ran 52 tests in 82.9 s, OK)
- `python3 -I tests/test_kinds.py` -> Pass (Ran 25 tests in 8.6 s, OK)
- `python3 -I tests/test_extras.py` -> Pass (Ran 33 tests in 36.9 s, OK)
- `python3 -I tests/test_sync_merge.py` -> Pass (Ran 4 tests in 3.1 s, OK)

Result:

Pass. These are the suites that read AGENTS.md. This helper did not run the whole repository suite; `.taskcheck` covers it.

## .taskcheck

Result:

Not run by this helper (left to the parent worker; `done` runs it).

## Bugs found

None.

## Coverage

Status: not applicable. The task changes only documentation (`AGENTS.md`, `README.md`) and tests. No production
source file is in the task coverage scope, and the project has no coverage tooling configured for docs or for
these Python scripts (none appears in `.taskcheck`). This is not a 100% claim.

Metric: whole-file coverage of task-changed production files: N/A (no production files in scope).
Changed-line coverage: not measured (no production lines changed).

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: board-docs-heredoc; base
  554db179a80c1e3a46b7ce33119ec99b7dfcee8f; measured HEAD bb84ead; task commits 5b0763c, bbe0b42, bb84ead (from
  the parent and `git log 554db179..HEAD`).
- Source/test snapshot identifier (including uncommitted inputs): HEAD bb84ead plus uncommitted
  `tests/test_board_docs.py` (git blob 91efd39a301dbd7765b59e3a01f64d10f167e5a8). Other blobs: `tests/test_board_branch.py`
  85fb0d5032107d5c1811bc335ffd1098a8f6b32f, `AGENTS.md` 18107da0ebbda9f055b8ec6bea66c967ed77e519, `README.md`
  42d66c4a151ae681a0820857ea9af5cc38808577.
- Exact included files; renamed/deleted/excluded files and reasons: none included. `AGENTS.md` and `README.md` are
  docs, checked by the text and bash tests above. Test and report files are excluded.
- Provider/version, command, working directory, and test selection: N/A (no coverage provider configured).
- Run start/completion time and exit status: N/A.
- Generated report paths and report hashes/run identifier: N/A.
- Evidence outputs are fresh and inputs stayed unchanged: N/A for coverage. The test runs above used the snapshot
  listed here.
- Final run after latest test additions and production fixes: yes. All suites ran after the fixer's commit
  bb84ead and after this round's test addition.

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| (no production files in scope) | N/A | N/A | N/A | N/A |

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| N/A | N/A | Docs-only task |

## Unable to test

- Criterion 4 is a process rule, not testable behaviour. No bug was found, so nothing needed filing.
- `.taskcheck` was not run by this helper. The parent worker runs it.

## Summary

Tests added and all validation passed (`.taskcheck` is left to the parent worker).
