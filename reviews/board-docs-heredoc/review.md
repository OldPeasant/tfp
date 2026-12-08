# Code Review

Date: 2026-12-08

Task: board-docs-heredoc - Board docs: taskedit --create via heredoc; Chores section points to step 7

Scope: round 2. Full task diff `git diff 554db179..HEAD -- . ':!reviews' ':!tasks'` (AGENTS.md, README.md, tests/test_board_branch.py, tests/test_board_docs.py). It covers the task commit 5b0763c and the fix commit bb84ead. bbe0b42 only adds reports and tests that bb84ead then adjusts.

Requirements:
- Task acceptance criteria and Notes/assumption (`python tasks.py show board-docs-heredoc`)
- Round 1 review (CR-1) and reviews/board-docs-heredoc/fixes.md
- AGENTS.md (Chores rules, Evidence), dashboard/taskedit.py (`split_front`, `--create`)
- Parent instruction: the step-7 heredoc fence moved to column 0 so raw copy-paste works. The rendered list ends there, and that trade-off was accepted.

Git range:
- Branch: main
- HEAD: bb84ead
- Base/start: 554db179a80c1e3a46b7ce33119ec99b7dfcee8f
- Commits reviewed: 3 (5b0763c, bbe0b42, bb84ead)
- Uncommitted changes: none

Summary: 0 P0, 0 P1, 0 P2, 0 P3

## Verification performed

- **Round 1 CR-1 resolved:** AGENTS.md:59-61 now reads "file a task for it (`new`, or step 7's `taskedit.py --create` on a migrated board)". This matches the "While on a required task" bullet (line 63) and the Chores intro (lines 52-53). The fixer left `templates/kinds/chore.md` unchanged and explained why (it has no matching bullet). That reason is valid: the round 1 suggestion called that change optional.
- **Column-0 heredoc (AGENTS.md:32-41):** the opening fence, the `python ... <<'EOF'` line, `---`, the front matter, the body placeholder, `EOF` and the closing fence all start at column 0. A raw copy-paste is now valid Bash. The quoted `'EOF'` delimiter keeps `$` and backticks in the body literal, and the plain `<<` heredoc ends correctly at `EOF`. `split_front` accepts the `---` at column 0. Step 7 has no blank lines, so `blocks()` in tests/test_board_docs.py still treats lines 27-45 as one step-7 block. In rendered CommonMark, line 42 becomes a separate paragraph and steps 8-9 render as a list that starts at 8. The numbers and all the text stay correct. The parent accepted this trade-off.
- **Tests run the raw text:** both bash tests in tests/test_board_branch.py:231-273 match the block with `^```\n(python ...\nEOF)\n```$` (re.M | re.S). They fill in only the placeholders and run the block verbatim with `bash -c`. Re-indenting the block would make the regex stop matching and the tests fail, so this regression is guarded. The test in test_board_docs.py passes the heredoc body verbatim to `split_front`.
- **Criterion 1:** AGENTS.md step 7 shows the heredoc form. README.md:227-231 shows `--create <<'EOF'` ... `EOF`, points to AGENTS.md step 7, and no longer shows `/tmp` for create. The README edit flow still uses `/tmp/<id>.md`, which the recorded assumption covers (a human editing an existing task needs a file).
- **Criterion 2:** the Chores section points to step 7 in all three places. The new tests `test_agents_md_chores_point_to_step7_on_a_migrated_board`, `test_agents_md_step7_heredoc_is_a_valid_task`, `test_readme_creates_tasks_on_a_migrated_board_with_a_heredoc` and the `kind: chore` bash test cover this.
- **Criterion 3:** only docs and tests changed, no production code. In the existing tests, one assertion changed (`/tmp` string -> heredoc string, plus `assertNotIn("/tmp/", step7)`) and one docstring was reworded. The assumption records the assertion change, which criterion 2 requires. No other existing assertion was weakened or removed.
- **Criterion 4:** no new test revealed a bug.
- **No other stale references:** `--create < /tmp` no longer appears in AGENTS.md, README.md, tasks.py or dashboard/ outside reviews/ and tasks/ history. The testbed/project/*/AGENTS.md seed copies are snapshots outside this task's `touches`.
- **Runs (this review):**
  - `python3 -I tests/test_board_docs.py` -> 18 tests OK
  - `python3 -I tests/test_board_branch.py` -> 52 tests OK
  - `python3 -I tests/test_kinds.py` -> OK
  - `python3 -I tests/test_extras.py` -> OK
  - `.taskcheck` was not run by this reviewer. The parent worker owns that run.

## P0 Critical

None.

## P1 High

None.

## P2 Medium

None.

## P3 Low

None.

## Review conclusion

No material issues found. Round 1 CR-1 is resolved. The column-0 heredoc fix is correct, and tests run the raw text verbatim. All four acceptance criteria are met, and nothing regressed.
