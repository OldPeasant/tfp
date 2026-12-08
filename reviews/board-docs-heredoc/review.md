# Code Review

Date: 2026-12-08

Task: board-docs-heredoc - Board docs: taskedit --create via heredoc; Chores section points to step 7

Scope: 554db179a80c1e3a46b7ce33119ec99b7dfcee8f..5f884d9 (task commit). In the current clone that commit was rebased to 5b0763c on main. `git range-diff` shows the two are identical, and `git diff 5f884d9 5b0763c` differs only in `tasks/board-docs-heredoc.md`, where the assumption line comes from the parallel `assume` commit.

Requirements:
- Task acceptance criteria and Notes/assumption (`python tasks.py show board-docs-heredoc`)
- reviews/p1-board-docs/review.md (P3 CR-1 and CR-2, which led to this task)
- AGENTS.md (Chores rules, Evidence), dashboard/taskedit.py (`split_front`, `--create`), .claude/agent-settings.json

Git range:
- Branch: main
- HEAD: 5b0763cf88fa745530f473173a831dff3e28e81d (rebased copy of 5f884d9)
- Base/start: 554db179a80c1e3a46b7ce33119ec99b7dfcee8f
- Commits reviewed: 1

Summary: 0 P0, 0 P1, 0 P2, 1 P3

## Verification performed

- **Criterion 1 (heredoc, no scratch file):** AGENTS.md step 7 (lines 31-43) now contains a fenced block with `python dashboard/taskedit.py <id> --create <<'EOF'` ... `EOF`. README (lines 227-230) points to it, and the `/tmp/<id>.md` scratch file is gone from the create flow. The README edit flow (`show > /tmp/<id>.md`) is unchanged. A recorded assumption explains why: it is for humans editing an existing file.
  - Bash quoting: the delimiter is quoted (`'EOF'`), so `$`, backticks and `<...>` in a task body are passed literally. The `<id>`/`<title>` placeholders on the command line are clearly placeholders, and the test fills them in before running.
  - Indentation: the fence and its content use the list item's 3-space content indent. CommonMark strips that indent, so the rendered block starts at column 0 and has a valid `EOF` terminator and `---` front matter. An agent that copied the raw indented text literally would break both the heredoc terminator (plain `<<`, not `<<-`) and `split_front` (`re.match(r"---\n...")`). This is ordinary Markdown list-code convention, and an LLM reader would not normally keep the indent, so I am not reporting it as a finding.
  - Front matter: `split_front` (taskedit.py:18-27) parses the de-indented block as `title`, `deps`, `touches`, with the template placeholder as the body. `deps: [a, b]` matches the format `parse_text` expects.
  - Run: `python3 -I tests/test_board_branch.py Migration.test_agents_md_step7_heredoc_run_by_bash_creates_the_task` -> 1 test OK. This test extracts the block from AGENTS.md, runs it with `bash -c` on a migrated board, and checks `CREATED h: pushed to origin/board`, the fields, `status: todo`, no `EOF` in the body, and a clean working tree.
- **Criterion 2 (Chores points to step 7, tests updated):** AGENTS.md:52-53 and :62 mention `taskedit.py --create` with `kind: chore` on a migrated board, see step 7. The new tests `test_agents_md_step7_heredoc_is_a_valid_task` and `test_agents_md_chores_point_to_step7_on_a_migrated_board` cover this. `python3 -I tests/test_board_docs.py` -> 16 tests OK.
- **Criterion 3 (behaviour unchanged):** only docs and tests changed. One existing assertion was changed: the `/tmp/<id>.md` string in `test_agents_md_step7_explains_new_on_a_migrated_board` now checks the heredoc form. This is needed for criterion 2 and is recorded as an assumption. No other assertion was removed or weakened.
- **Criterion 4:** none of the new tests revealed a bug, so there was nothing to file.
- Permissions: `.claude/agent-settings.json` allows `Bash(python:*)`. I did not check whether Claude Code's prefix matching accepts a multi-line heredoc command in a headless run. That is a runtime question outside this diff, so I am not reporting it as a finding.

## P0 Critical

None.

## P1 High

None.

## P2 Medium

None.

## P3 Low

- [ ] **CR-1 | The Chores bullet "A new test reveals a bug?" still points only to `new`**
    - File: `AGENTS.md:59`
    - Category: Correctness
    - Problem: The Chores section now points to step 7 for creating chores on a migrated board (lines 52-53 and 62). The bullet two lines below still says "file a task for it (`new`)" and has no such pointer. On a migrated board, `new` pushes a claimable skeleton bug task to `board` before its Goal and criteria are written. This is the same window that p1-board-docs CR-1 and this task close for chores.
    - Why it matters: Agents follow the Chores section literally. A bug task filed this way is a required task, so `next` offers it before chores, which makes it more likely to be claimed empty than a chore.
    - Suggested fix: Change it to "file a task for it (`new`, or step 7's `taskedit.py --create` on a migrated board)", matching line 62. Optionally make the same change to the matching line in `templates/kinds/chore.md`.

## Review conclusion

No material issues found. All four acceptance criteria are met. The heredoc example is correct Bash, parses with `split_front` and creates the task on `board` when run as printed. The one P3 is an optional consistency fix to the docs.
