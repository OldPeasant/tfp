# Fix Report

Date: 2026-12-08

Task: p1-board-docs - Docs and agent templates for the board on its own branch

Scope: current task; findings CR-1..CR-4 of reviews/p1-board-docs/review.md (docs only, plus regression checks in tests/test_board_docs.py)

## Fixed findings

### CR-1 - Migrated-board `new` flow publishes a claimable skeleton before Goal/criteria exist

Files changed:
- `AGENTS.md`
- `README.md`
- `tests/test_board_docs.py`

Problem:
On a migrated board `cmd_new` pushes `status: todo` with only the kind template straight to `board`
(tasks.py `cmd_new`/`write_new`). The documented follow-up edit (`show > t.md`, `taskedit.py`) left a window
in which another agent could claim the empty task, after which taskedit refuses the edit (in progress).

Fix:
Verified against dashboard/taskedit.py: `--create` needs a front matter block with a non-empty `title`,
refuses an existing id, sets `status: todo`/`owner:` itself (protocol fields from stdin are ignored), adds
`deps: []` if missing, validates with `problems()` and publishes in one push via `T.publish` (to `board` on
a migrated board). Kinds are not applied by taskedit, so the docs tell the author to write `kind:` and
start from `templates/kinds/<kind>.md`. Chose `--create` over `new` + `hold` + edit + `unhold`: one push,
no window, no extra state changes. AGENTS.md step 7 now says: unmigrated, run `new`, fill in Goal and
criteria, commit and push; migrated, write the complete task to `/tmp/<id>.md` and run
`python dashboard/taskedit.py <id> --create < /tmp/<id>.md`. The README section "The board on its own
branch" explains the same thing and says why. The test asserts that the `--create` command appears in step 7.
The phrase "`new` commits and pushes the task to `board` itself" was kept because an existing assertion
checks for it.

Validation:
- `python3 -I tests/test_board_docs.py` - Pass (14 tests)

### CR-2 - SETUP allow-list template does not permit `dashboard/taskedit.py`

Files changed:
- `SETUP.md`
- `tests/test_board_docs.py`

Problem:
Agents are told to run `python dashboard/taskedit.py`, but the A.5 allow list only allowed `tasks.py`.

Fix:
Added `"Bash(python dashboard/taskedit.py:*)"` and `"Bash(python3 dashboard/taskedit.py:*)"` to the A.5 allow
list. The SETUP "keep the board off main" paragraph now points at those rules. This repo's
`.claude/agent-settings.json` already allows `Bash(python:*)`/`Bash(python3:*)`, so it is consistent and
was not changed. A regression test checks the two rules are in SETUP.md.

Validation:
- `python3 -I tests/test_board_docs.py` - Pass

### CR-3 - Scratch file `t.md` written in the repository root

Files changed:
- `README.md` (both "Changing the plan" and "The board on its own branch")
- `AGENTS.md` (the step-7 text that used it was rewritten; now `/tmp/<id>.md`)
- `tests/test_board_docs.py`

Problem:
`show <id> > t.md` leaves an untracked file in the working tree that a later `git add -A` can commit.

Fix:
All examples use `/tmp/<id>.md`. README says to keep these files out of the working tree and why. A test
fails if `> t.md` / `< t.md` reappears in AGENTS.md, README.md or SETUP.md.

Validation:
- `python3 -I tests/test_board_docs.py` - Pass

### CR-4 - Step 7's last sentence not rewrapped

Files changed:
- `AGENTS.md`

Problem:
One line of about 170 characters in step 7.

Fix:
Step 7 is rewrapped. All of its lines are now at most 110 characters.

Validation:
- Line-length scan of AGENTS.md: no step-7 line over 110 characters

## Not fixed

None.

Note (not a finding, outside docs-only scope): tasks.py `BOARD_EDIT` hint (tasks.py:807) still prints the
`show <id> > t.md` recipe in the `drop` hint. Changing it is a code change in tasks.py, outside this task's
`touches`. It also has a test (test_board_branch.py `test_drop_hint_points_at_the_board_not_at_a_tasks_folder`).
The parent worker may want to file a chore for it.

## Validation summary

Focused tests:
- `python3 -I tests/test_board_docs.py` - Pass (14 tests, 3 new/extended assertions for CR-1..CR-3)
- `python3 -I tests/test_board_branch.py` - Pass (49 tests)
- `diff -r templates/claude-agents .claude/agents` - identical (no template changes were needed: no `t.md` or taskedit text in them)

Full test suite:
- `sh .taskcheck` - Pass (runs every test file in the project check)

Lint/type-check/build:
- Not applicable (docs-only change)

`.taskcheck`:
- Pass

Remaining unresolved findings:
0

## Final status

All validated findings fixed and validation passed.
