# Fix Report

Date: 2026-12-08

Task: board-docs-heredoc - Board docs: taskedit --create via heredoc; Chores section points to step 7

Scope: current task, the findings approved by the parent worker from reviews/board-docs-heredoc/review.md and
reviews/board-docs-heredoc/tests.md (docs and tests only). Base: HEAD bbe0b42, uncommitted working tree.

## Fixed findings

### CR-1 - The Chores bullet "A new test reveals a bug?" points only to `new`

Files changed:
- `AGENTS.md`

Problem:
On a migrated board, `new` pushes a claimable empty skeleton to `board`. The bullet was the only place in the
Chores section that did not mention the step 7 alternative.

Fix:
The bullet now reads "file a task for it (`new`, or step 7's `taskedit.py --create` on a migrated board)",
which matches the "While on a required task" bullet. I left `templates/kinds/chore.md` unchanged. It has no
"A new test reveals a bug?" bullet. Its criterion ("filed as its own task (`tasks.py new`)") is worded
differently, so the condition for changing it was not met.

Validation:
- `python3 -I tests/test_board_docs.py` - Pass (17 tests)

### Indentation risk - Step 7 heredoc indented 3 spaces (review.md verification note, tests.md observation)

Files changed:
- `AGENTS.md`
- `tests/test_board_branch.py`
- `tests/test_board_docs.py`

Problem:
The fenced heredoc block in step 7 used the list item's 3-space indent. A literal copy of the raw text gave
`   EOF`, which does not end a `<<'EOF'` heredoc, and an indented `---`, which `split_front` rejects. The bash
tests stripped the indentation before running the block, so they did not catch this.

Fix:
- AGENTS.md: the fence lines and contents of the step 7 block now start at column 0. The step 7 text before
  and after the block is unchanged, and there are no blank lines inside step 7. `blocks()` in
  test_board_docs.py still treats the heredoc as part of step 7. With the block at column 0 no extra note
  about `EOF` is needed, so I did not add one.
- tests/test_board_branch.py (`test_agents_md_step7_heredoc_run_by_bash_creates_the_task`,
  `test_agents_md_step7_heredoc_with_kind_chore_creates_a_chore`): the regex now requires the fence, the
  `python ...` line and `EOF` at column 0 (`^```\n(python ...\nEOF)\n```$`, re.M). The block runs through
  `bash -c` verbatim, with no stripping, so the tests prove that a raw copy-paste works. With the old
  indented block the regex would not match and the tests would fail.
- tests/test_board_docs.py (`test_agents_md_step7_heredoc_is_a_valid_task`): the heredoc body is also passed
  to `split_front` verbatim (terminator `\nEOF\n` at column 0), not line-stripped. This is a small change that
  keeps the test consistent with the change above. Its assertions are unchanged.
- Rendering side effect: in CommonMark a fence at column 0 ends the list item. The rendered page therefore
  shows the code block and the "(optional front matter ...)" text outside step 7, and steps 8-9 render as a
  new list that starts at 8. All the text and the numbering stay correct. The parent asked for this trade-off,
  which keeps the raw text copy-paste safe.

Validation:
- `python3 -I tests/test_board_docs.py` - Pass (17 tests)
- `python3 -I tests/test_board_branch.py` - Pass (52 tests)

### Stale docstring - test_taskedit_create_puts_a_complete_task_on_board_in_one_push

Files changed:
- `tests/test_board_branch.py`

Problem:
The docstring still described `--create < /tmp/<id>.md`. The test feeds stdin directly.

Fix:
The docstring now describes `taskedit.py <id> --create` with the task on stdin, and says protocol fields
come "not from stdin". The test code is unchanged.

Validation:
- `python3 -I tests/test_board_branch.py` - Pass (52 tests)

## Not fixed

None.

## Validation summary

Focused tests:
- `python3 -I tests/test_board_docs.py` - Pass (17 tests OK)
- `python3 -I tests/test_board_branch.py` - Pass (52 tests OK)

Full test suite:
- Not run in full. The other suites that read AGENTS.md also pass: `python3 -I tests/test_kinds.py` - OK,
  `python3 -I tests/test_extras.py` - OK, `python3 -I tests/test_sync_merge.py` - OK.

Lint/type-check/build:
- Not applicable (no lint or type-check in the project workflow).

`.taskcheck`:
- Not run. The sandbox required approval for `bash .taskcheck` in this helper. The parent worker must run it.

Remaining unresolved findings:
0

## Final status

All validated findings fixed and validation passed (`.taskcheck` left to the parent worker).
