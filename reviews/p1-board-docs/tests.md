# Test Report

Date: 2026-12-08

Task: p1-board-docs - Docs and agent templates for the board on its own branch

Scope: commit 163fcecabfe54ff2bb00bd4a6b4edcd0f3fe077e (base c008b85e154e4bee5497964f37654337e210cb91, the parent `163fcec^`; the parent worker named this as the only task commit). Changed files: AGENTS.md, README.md, SETUP.md, templates/claude-agents/{code-reviewer,test-writer,fixer}.md, .claude/agents/{code-reviewer,test-writer,fixer}.md. All are documentation. There are no production code changes. Working tree at measurement: HEAD 163fcec, plus one untracked file, tests/test_board_docs.py (sha256 59f62167e911be6e8e1a55880c0b3e4aeaae808cf065d122a40ecf3288a31eac).

Requirements:
- The acceptance criteria of task p1-board-docs (`python tasks.py show p1-board-docs`)
- AGENTS.md (task protocol, quality gate)
- The parent worker's instructions: a cheap, robust doc test only if it is worthwhile

## Test files changed

- `tests/test_board_docs.py` (new, untracked, not committed)

## Tests added or updated

Count: 12

The tests are static text checks. They use no git and no subprocess, and they take about 4 ms. The doc tests:
- `test_no_task_path_instruction_breaks_on_a_migrated_board`: in AGENTS.md, templates/claude-agents/*.md and .claude/agents/*.md, every paragraph or list item that names `tasks/<...>`, `tasks/{...}` or `tasks/*.md` must also say what happens on a migrated board.
- `test_installed_sub_agents_match_templates`: the .claude/agents/ copies must be byte-identical to templates/claude-agents/, with the same set of files.
- Checks for the required wording: `python tasks.py show <id>` and `board where` in AGENTS.md; `python tasks.py show <task-id>` in each template; step 7 explains that `new` pushes to `board` itself.
- `test_documented_commands_exist`: the commands the docs point to exist (`add_parser("show"`, `board` with choices `init`/`where`, and `dashboard/taskedit.py`).
- README and SETUP: both document `board init` and `board where`. The README section "The board on its own branch" has "When to migrate", and `tasks.py freeze` comes before the `board init` step. SETUP says "`freeze` first".

The `Checker` tests run the checker on the old wording, taken from the pre-commit diff and inlined: the old test-writer "read: `tasks/<task-id>.md`", the old AGENTS intro "Work is tracked in `tasks/*.md`", and a `tasks/{id}.md` list item. The checker must flag each of these, and it must accept the new step-7 wording. This shows the doc assertions are not vacuous. I could not run the test against the actual `163fcec^` files because shell permission was denied for `git show <rev>:<file>` into a temp dir.

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| AC1: AGENTS.md and templates/claude-agents/*.md say to read a task with `python tasks.py show <id>`; step 7 explains `new` on a migrated board | `test_agents_md_reads_tasks_with_show`, `test_sub_agent_templates_read_tasks_with_show`, `test_agents_md_step7_explains_new_on_a_migrated_board`, `test_documented_commands_exist`, `test_installed_sub_agents_match_templates` | `python3 -I tests/test_board_docs.py -v` | Pass |
| AC2: README/SETUP document `tasks.py board init` / `board where` and when to migrate (freeze first) | `test_readme_and_setup_document_board_init_and_where` | `python3 -I tests/test_board_docs.py -v` | Pass |
| AC3: grep for `tasks/<id>` / `tasks/{id}` in agent-facing text finds no instruction that breaks on a migrated board | `test_no_task_path_instruction_breaks_on_a_migrated_board`, plus the 4 `Checker` tests | `python3 -I tests/test_board_docs.py -v` | Pass |

Manual check for AC3 (beyond the test): `grep -rnE 'tasks/(<\|\{)' AGENTS.md templates .claude/agents README.md SETUP.md` finds only AGENTS.md:28. That is step 7's "commit and push the new `tasks/<id>.md`", and the same item goes on to explain the migrated-board case, so it is acceptable. The other `tasks/{...}` hits in the repo are code (tasks.py, board.py, dashboard), tests, reviews, or task files. None of them is agent-facing instruction text. testbed/project/{a,b}/AGENTS.md still have the old "Work is tracked in `tasks/*.md`" intro. They are testbed fixtures outside this task's `touches`, and the test does not include them. The parent should decide whether this needs a follow-up chore.

## Focused test execution

Command:

`python3 -I tests/test_board_docs.py -v`

Result:

Pass (Ran 12 tests in 0.004s, OK)

## Full test execution

Command:

`sh .taskcheck`

Result:

Not run: shell permission was denied for this sub-agent. The parent worker must run it. The new test does not touch git or the network and changes nothing, so it cannot affect the other suites.

## .taskcheck

Result:

Not run: permission denied, see above. Recommendation: add `tests/test_board_docs.py` to the `for f in ...` list in `.taskcheck`. It costs about 4 ms and has no dependencies. Without it in the check, the template/installed-copy identity and the "no bare `tasks/<id>.md` instruction" rules will drift the next time someone edits one copy. I did not edit .taskcheck.

## Bugs found

None.

## Coverage

Status: not applicable. The task changes only Markdown documentation. There is no executable production code in scope, so line, branch and function coverage are undefined, and the project's coverage tooling cannot instrument Markdown.

Metric: whole-file coverage of task-changed production files: N/A (0 production files in scope).
Changed-line coverage: not measured, for the same reason.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: p1-board-docs; base c008b85e154e4bee5497964f37654337e210cb91; HEAD 163fcecabfe54ff2bb00bd4a6b4edcd0f3fe077e; the task-owned commit is 163fcec (named by the parent, and matched to the task `touches` plus the .claude/agents installed copies).
- Source/test snapshot identifier (including uncommitted inputs): HEAD 163fcec plus untracked tests/test_board_docs.py, sha256 59f62167e911be6e8e1a55880c0b3e4aeaae808cf065d122a40ecf3288a31eac.
- Exact included files; renamed/deleted/excluded files and reasons: all 9 changed files are excluded from coverage because they are Markdown documentation. Their content is checked by the text tests above instead.
- Provider/version, command, working directory, and test selection: no coverage run (not applicable).
- Run start/completion time and exit status: N/A.
- Generated report paths and report hashes/run identifier: none.
- Evidence outputs are fresh and inputs stayed unchanged: the focused test ran on the snapshot above.
- Final run after latest test additions and production fixes: yes for the focused test. No production fixes were made.

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| (none: docs only) | N/A | N/A | N/A | N/A |

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| N/A | Doc correctness | Covered by the text assertions in tests/test_board_docs.py |

## Unable to test

- Whether a real agent actually follows the new wording on a migrated board. That is behavioural and cannot be unit-tested. The commands the docs name exist, which the test checks statically.
- Running the checker against the real `163fcec^` file versions. Shell permission was denied, so I used inlined copies of the old wording instead.
- `.taskcheck` and the full suite: permission denied. The parent worker must run them.

## Summary

Tests added and the focused tests passed. No production defects were found. The full `.taskcheck` was not run by this sub-agent, and the parent worker must run it.
