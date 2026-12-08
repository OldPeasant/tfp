# Demo repo setup files

What each demo repo starts from (D22, D27). `tb-repos` seeds the repos from here; this folder is
not used anywhere else.

| Folder | Repo | Board |
|---|---|---|
| `a/` | `tfp-testbed-k8s` (GitLab, Python, k3d) | `tba-*` |
| `b/` | `tfp-testbed-compose` (GitHub, TypeScript, compose) | `tbb-*` |

Each folder has:
- `SPEC.md`: the project's own spec: stack, layout, commands, what differs from the other project.
  The shared contract is not repeated there.
- `AGENTS.md`: TFP's `AGENTS.md` (the task protocol, verbatim) plus a "Project notes" section.
  When TFP's `AGENTS.md` changes before seeding, rebuild it: everything above
  `# Project notes` is TFP's file, everything from there on is the project's.
- `.taskcheck` and `scripts/check.sh`: the check. On the empty skeleton it only checks that the
  setup files are there and the board is valid, so it passes; the `*-scaffold` task replaces it
  with lint and tests.
- `tasks/`: the first board, ready to commit as the repo's `tasks/`.

## Seeding a repo (what `tb-repos` does)

In a clone of the demo repo (over the SSH alias, see `tasks/tb-repos.md` in TFP):
1. Install TFP as SETUP.md A.3 describes (`tasks.py`, `agents.py`, `board.py`, `repos.py`,
   `.gitignore`), and A.6: `.claude/agents/` from `templates/claude-agents/`.
2. Copy this folder's content to the repo root (`cp -r testbed/project/<a|b>/. <repo>/`).
3. Copy the shared contract: `testbed/SPEC.md` -> `docs/testbed-spec.md`,
   `testbed/environments.md` -> `docs/testbed-environments.md`. These copies are read-only in the
   demo repo; changes are made in TFP and copied again.
4. Switch the review-evidence gate on (SETUP.md A.8): `templates/quality/QUALITY.md` ->
   `docs/QUALITY.md`. The test bed should exercise TFP the way real projects use it.
5. `.claude/agent-settings.json` (SETUP.md A.5; the agents' rules, not `.claude/settings.json`) with
   the base list plus the stack's tools:
   - (a): `Bash(uv:*)`, `Bash(pytest:*)`, `Bash(ruff:*)`, `Bash(docker:*)`, `Bash(helm:*)`,
     `Bash(k3d:*)`, `Bash(kubectl:*)`, `Bash(curl:*)`, `Bash(sh scripts/:*)`;
   - (b): `Bash(npm:*)`, `Bash(npx:*)`, `Bash(node:*)`, `Bash(docker:*)`, `Bash(curl:*)`,
     `Bash(sh scripts/:*)`.
6. `python tasks.py check`, `sh .taskcheck` (must pass), commit, push to `main`.
