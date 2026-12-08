---
title: Docs and agent templates for the board on its own branch
status: done
owner: dell26/agent-1
deps: [p1-board-branch, p1-living-spec]
touches: [AGENTS.md,templates/claude-agents/code-reviewer.md,templates/claude-agents/test-writer.md,templates/claude-agents/fixer.md,README.md,SETUP.md]
prio: 2
lease_until: 
---
## Goal

After `p1-board-branch`, a migrated project has no `tasks/` on main. Agent-facing guidance still says to read
or commit `tasks/<id>.md`. Update it so agents and humans on a migrated board know where the board is.

## Acceptance criteria
- [x] AGENTS.md (and templates/claude-agents/{code-reviewer,test-writer,fixer}.md and any other template that
      names `tasks/<id>.md`) say to read a task with `python tasks.py show <id>`, valid on both migrated and
      unmigrated boards; step 7 (`new`) explains that on a migrated board `new` pushes to `board` itself.
  - verified (2026-12-08 09:19+0100 by dell26/agent-1): read AGENTS.md intro + step 7 and templates/claude-agents/{code-reviewer,test-writer,fixer}.md (+ identical .claude/agents copies): all read tasks with 'python tasks.py show <id>'; step 7 says new pushes to board itself on a migrated board; python3 -I tests/test_board_docs.py -> 14 OK; python3 -I tests/test_board_branch.py (show/new/taskedit --create on migrated board) -> 50 OK
- [x] README/SETUP document `tasks.py board init` / `board where` and when to migrate (freeze first).
  - verified (2026-12-08 09:19+0100 by dell26/agent-1): README section 'The board on its own branch' (board init, board where with exact output, when to migrate: freeze first, steps) + SETUP D note; checked against tasks.py cmd_board and Migration.test_init_moves_tasks_in_one_commit_on_each_side / test_new_freeze_... (pass); test_board_docs README/SETUP checks -> OK
- [x] grep for `tasks/<id>` / `tasks/{id}` in agent-facing text finds no instruction that breaks on a migrated board.
  - verified (2026-12-08 09:19+0100 by dell26/agent-1): grep -rnE 'tasks/(<id>|\{id\}|<task-id>)' AGENTS.md README.md SETUP.md TEAM.md templates/ .claude/agents/ dashboard/README.md -> only AGENTS.md step 7 unmigrated-path sentence (migrated case explained next to it); enforced by tests/test_board_docs.py in .taskcheck -> OK

## Notes
- Found by the code review of p1-board-branch (finding CR-5): those files were outside its `touches`.
- ASSUMPTION (2026-12-08 09:10+0100 by dell26/agent-1): testbed/project/{a,b}/AGENTS.md (seed copies for the demo repos) still say tasks/*.md; left unchanged: outside touches, and those boards are unmigrated
- ASSUMPTION (2026-12-08 09:10+0100 by dell26/agent-1): Also updated .claude/agents/*.md (this repo's own copies of templates/claude-agents) to keep them identical; added tests/test_board_docs.py to .taskcheck (outside touches, read-only doc test)
- done by dell26/agent-1: `for f in tests/test_agent_settings.py tests/test_board_branch.py tests/test_skip_touches.py tests/test_sync_merge.py tests/test_assumptions.py tests/test_done_gate.py tests/test_wip_backup.py tests/test_quality_gate.py tests/test_overbudget.py tests/test_chores.py tests/test_extras.py tests/test_chore_runner.py tests/test_board_limits.py tests/test_kinds.py tests/test_board_docs.py; do python3 -I "$f" >/dev/null 2>&1 || { echo "FAIL $f"; python3 -I "$f" 2>&1 | tail -30; exit 1; }; done; bash tests/test_publish.sh >/dev/null 2>&1 || { echo "FAIL tests/test_publish.sh"; exit 1; }` passed in 319s on d118812fe; criteria verified 3/3
