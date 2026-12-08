# Test Report

Date: 2026-12-08

Task: p1-board-docs - Docs and agent templates for the board on its own branch

Scope: the final revision after the fix commit. The parent named the final code as 00bb6e0. The parent rebased while this run was in progress, and the same content is now commit 64376d2af203be4171118187c94c36f87eca6452. `git diff 00bb6e0 64376d2` differs only in tasks/p1-board-docs.md, which is board state.
- Immutable base: 96ba5fa886bf0ab4e611f2e69a39eaf11e519dfb (the parent of the first task commit).
- Task-owned commits: 2265577 (docs/templates), e1bff35 (doc test, .taskcheck, reports) and 64376d2 (review fixes). Ownership comes from the `p1-board-docs:` commit subjects and the commits the parent named.
- Measured HEAD: 3cb81f6834107b9c7b3f244acff32aefed36e78d. It sits on top of 64376d2 and adds only tasks/board-edit-hint-tmp.md, a chore filed by another commit. That file is excluded because it is board state and not part of this task.
- Task-changed files: AGENTS.md, README.md, SETUP.md, templates/claude-agents/{code-reviewer,test-writer,fixer}.md, .claude/agents/{code-reviewer,test-writer,fixer}.md, .taskcheck, tests/test_board_docs.py and reviews/p1-board-docs/*. None of them is production code.
- Uncommitted input: the new test in tests/test_board_branch.py (modified, not committed).

Requirements:
- The acceptance criteria of task p1-board-docs (`python tasks.py show p1-board-docs`)
- AGENTS.md step 7 as changed by the fix commit: on a migrated board, create the complete task with `python dashboard/taskedit.py <id> --create < /tmp/<id>.md`, which "refuses an existing id or a task that would break the board".
- The parent worker's instruction: check whether tests/test_board_branch.py covers `taskedit.py --create` on a migrated board, and if not, add one focused test.

## Test files changed

- `tests/test_board_branch.py` (one test added, not committed)
- `tests/test_board_docs.py` was not changed in this run. It already has the fix commit's checks for the new step-7 wording (14 tests).

## Tests added or updated

Count: 1

`Migration.test_taskedit_create_puts_a_complete_task_on_board_in_one_push` is new. Before it, tests/test_board_branch.py only called taskedit.py in edit mode (`b` and the drop-hint recipe). Nothing in the repo ran `--create` on a migrated board. The test does the following:
1. It migrates the board, then calls `taskedit.py c --create` from a separate agent clone. The input has front matter (title, `deps: [a, b]`, touches, kind, prio, plus a bogus `status: in_progress` / `owner: mallory`) and a body with Goal and criteria.
2. It asserts `CREATED c: pushed to origin/board`, and that `board` advanced by exactly one commit whose only changed path is `tasks/c.md`, with the subject `new task: c by agent-1`.
3. It asserts the pushed task is complete: title, deps, touches, Goal and criterion all present. The protocol fields come from the protocol, not from the input: the status a new task starts with, and an empty owner.
4. It asserts main is unchanged, main has no `tasks/c.md`, and the agent clone has no `tasks/` folder. After a fetch, another clone (`w`) sees the task with `tasks.py show c`.
5. It asserts `--create` is refused for an existing id. It checks both the just-created `c` and the migrated `a`: nonzero exit with `REFUSED: a task '<id>' exists already`, `board` does not move, and `c` keeps its content.

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1: AGENTS.md and the templates read tasks with `python tasks.py show <id>`; step 7 explains `new` on a migrated board | `test_board_docs.py` (`test_agents_md_reads_tasks_with_show`, `test_sub_agent_templates_read_tasks_with_show`, `test_agents_md_step7_explains_new_on_a_migrated_board`, `test_documented_commands_exist`, `test_installed_sub_agents_match_templates`, and the others) | `python3 -I tests/test_board_docs.py` | Pass (14 tests) |
| AC1 (step 7 recipe works as documented): `taskedit.py <id> --create` on a migrated board pushes the complete task to `board` in one commit, leaves main alone, and refuses an existing id | `Migration.test_taskedit_create_puts_a_complete_task_on_board_in_one_push` | `python3 -I tests/test_board_branch.py` | Pass |
| AC2: README/SETUP document `board init` / `board where` and when to migrate (freeze first) | `test_readme_and_setup_document_board_init_and_where` | `python3 -I tests/test_board_docs.py` | Pass |
| AC3: no agent-facing `tasks/<id>` / `tasks/{id}` instruction breaks on a migrated board | `test_no_task_path_instruction_breaks_on_a_migrated_board`, plus the `Checker` tests on the old wording | `python3 -I tests/test_board_docs.py` | Pass |

## Focused test execution

Command:

`python3 -I tests/test_board_branch.py Migration.test_taskedit_create_puts_a_complete_task_on_board_in_one_push -v`

Result:

Pass (1 test, 1.6 s). The first draft failed because the test was wrong: `tasks.py show` in the other clone reads its local `origin/board`, so I added a `git fetch`, the same as `test_graph_and_status_read_the_board_branch`. It was not a production defect.

## Full test execution

Command:

`python3 -I tests/test_board_branch.py` and `python3 -I tests/test_board_docs.py`

Result:

Pass. test_board_branch.py: Ran 50 tests in 80.3 s, OK. test_board_docs.py: Ran 14 tests in 0.004 s, OK.

## .taskcheck

Result:

Not run: the sub-agent was denied shell permission for `sh .taskcheck`. The parent worker must run it. .taskcheck already includes both tests/test_board_branch.py and tests/test_board_docs.py, so the new test runs there.

## Bugs found

None.

## Coverage

Status: not applicable. The task changes only Markdown documentation, the `.taskcheck` test list and tests. No executable production code is in scope, so the project's tooling cannot give statement, branch or function coverage for these files.

Metric: whole-file coverage of task-changed production files: N/A (0 production files in scope).
Changed-line coverage: not measured, for the same reason.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: p1-board-docs; base 96ba5fa886bf0ab4e611f2e69a39eaf11e519dfb; HEAD 3cb81f6834107b9c7b3f244acff32aefed36e78d. The task-owned commits are 2265577, e1bff35 and 64376d2 (the rebased 00bb6e0, which the parent named).
- Source/test snapshot identifier (including uncommitted inputs): HEAD 3cb81f6 plus the modified tests/test_board_branch.py, sha256 262286bad5c67c2dbd623b808b6a1796967deb181e6ccef70e8478f61cd54dc0. tests/test_board_docs.py is committed and unchanged, sha256 18398b4a6ae65be2a889af39c4b30d52ac83c238f5c7fb07c4ca056ee14929f2.
- Exact included files; renamed/deleted/excluded files and reasons: all task-changed files are docs, the test list or tests, so none can be instrumented. The doc content is checked by tests/test_board_docs.py. The step-7 recipe is checked as behaviour by the new test_board_branch.py test, which runs dashboard/taskedit.py and tasks.py. Those two files are pre-existing code that this task did not change. tasks/board-edit-hint-tmp.md is excluded because it is board state from another commit.
- Provider/version, command, working directory, and test selection: no coverage run (not applicable).
- Run start/completion time and exit status: N/A for coverage. Both test commands exited 0.
- Generated report paths and report hashes/run identifier: none.
- Evidence outputs are fresh and inputs stayed unchanged: the tests ran on the snapshot above. The parent's rebase to 64376d2/3cb81f6 happened before the full runs, and it changed only tasks/ files.
- Final run after latest test additions and production fixes: yes. The run includes the fix commit's content and the new test.

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| (none: docs only) | N/A | N/A | N/A | N/A |

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| AGENTS.md step 7 (`taskedit.py --create` recipe) | The documented command must really create the complete task on `board` in one push and refuse an existing id | Added `Migration.test_taskedit_create_puts_a_complete_task_on_board_in_one_push` |
| AGENTS.md step 7 "or a task that would break the board" | taskedit refuses a task that adds board problems (e.g. an unknown dep or a cycle) | Not tested here: it is pre-existing taskedit behaviour and not changed by this task. It is a candidate for a chore if wanted. |

## Unable to test

- Whether a real agent follows the new wording. That is behavioural and not unit-testable.
- `.taskcheck`: permission denied, so the parent worker must run it.

## Summary

Tests added and all validation passed: the new taskedit `--create` test, the full test_board_branch.py (50) and test_board_docs.py (14) all pass. No production defects were found. The parent worker still has to run `.taskcheck`.
