---
title: Docs and agent templates for the board on its own branch
status: in_progress
owner: dell26/agent-1
deps: [p1-board-branch, p1-living-spec]
touches: [AGENTS.md,templates/claude-agents/code-reviewer.md,templates/claude-agents/test-writer.md,templates/claude-agents/fixer.md,README.md,SETUP.md]
prio: 2
lease_until: 2026-12-08T08:37:58Z
---
## Goal

After `p1-board-branch`, a migrated project has no `tasks/` on main. Agent-facing guidance still says to read
or commit `tasks/<id>.md`. Update it so agents and humans on a migrated board know where the board is.

## Acceptance criteria
- [ ] AGENTS.md (and templates/claude-agents/{code-reviewer,test-writer,fixer}.md and any other template that
      names `tasks/<id>.md`) say to read a task with `python tasks.py show <id>`, valid on both migrated and
      unmigrated boards; step 7 (`new`) explains that on a migrated board `new` pushes to `board` itself.
- [ ] README/SETUP document `tasks.py board init` / `board where` and when to migrate (freeze first).
- [ ] grep for `tasks/<id>` / `tasks/{id}` in agent-facing text finds no instruction that breaks on a migrated board.

## Notes
- Found by the code review of p1-board-branch (finding CR-5): those files were outside its `touches`.
- ASSUMPTION (2026-12-08 09:10+0100 by dell26/agent-1): testbed/project/{a,b}/AGENTS.md (seed copies for the demo repos) still say tasks/*.md; left unchanged: outside touches, and those boards are unmigrated
- ASSUMPTION (2026-12-08 09:10+0100 by dell26/agent-1): Also updated .claude/agents/*.md (this repo's own copies of templates/claude-agents) to keep them identical; added tests/test_board_docs.py to .taskcheck (outside touches, read-only doc test)
