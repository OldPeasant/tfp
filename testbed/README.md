# TFP test bed

Two small demo projects that TFP agents build and run, so every phase of TFP is tried on real
projects before it is trusted (D10, D22, D27, D28). Both implement the same "short links" service and
differ in what matters to TFP: the forge, the stack and the deploy target.

| | Repo | Forge | Stack | Deploy target | Board |
|---|---|---|---|---|---|
| (a) | [tfp-testbed-k8s](https://gitlab.com/sonensei-group/tfp-testbed-k8s) | GitLab | Python (FastAPI) + Postgres | k3d + Helm | `tba-*` |
| (b) | [tfp-testbed-compose](https://github.com/OldPeasant/tfp-testbed-compose) | GitHub | TypeScript (Node) + Postgres, static frontend | docker compose | `tbb-*` |

What lives where:
- **Here, in TFP's `testbed/`** (TFP's test equipment, on TFP's own board as `tb-*` tasks):
  [SPEC.md](SPEC.md) (the shared contract both apps implement), [environments.md](environments.md)
  (DEV/QA/PROD and what a deploy means), [project/](project/README.md) (the setup files each demo repo
  was seeded from), the harness `testbed/up`, `down`, `deploy`... ([bin/README.md](bin/README.md)) and
  the phase checklist (`VERIFY.md`, task `tb-verify`).
- **In each demo repo** (a normal TFP project): its own `SPEC.md`, `AGENTS.md`, `.taskcheck`, the
  board in `tasks/`, the app, and read-only copies of the contract in `docs/testbed-spec.md` and
  `docs/testbed-environments.md`. The review-evidence gate is on (`docs/QUALITY.md`).

## Running agents on a demo repo

Agent machines reach the repos with a per-repo deploy key (write access to that repo only), through
SSH aliases in `~/.ssh/config`. Never use HTTPS for agents.

| | Clone URL for agents |
|---|---|
| (a) | `gitlab-tfp-testbed:sonensei-group/tfp-testbed-k8s.git` |
| (b) | `github-tfp-testbed:OldPeasant/tfp-testbed-compose.git` |

1. **Once per repo, by a human** (still open after seeding, see "State" below): commit
   `.claude/agent-settings.json` (the agents' permission rules, not `.claude/settings.json`, which
   would bind your own Claude sessions too) and `.claude/agents/` and push to `main`, as
   [project/README.md](project/README.md) steps 1 and 5 describe. Without the settings file the
   agents can't run anything (`agents.py` passes it with `--settings`):
   ```sh
   git clone <clone URL> && cd <repo>
   mkdir -p .claude/agents && cp ../tfp/templates/claude-agents/*.md .claude/agents/
   # .claude/agent-settings.json: TFP's base list (SETUP.md A.5) plus the stack's tools from project/README.md
   git add .claude && git commit -m "Claude settings and quality sub-agents" && git push
   ```
2. **Each agent machine:** the stack's tools from the repo's `SPEC.md` / `docs/ARCHITECTURE.md`
   (Docker for both; for (a) also Python 3.13 + uv, k3d, Helm, kubectl; for (b) Node 24), plus what
   [TFP's TEAM.md](../TEAM.md) lists (Python 3, git, Claude Code logged in, no `ANTHROPIC_API_KEY`).
3. **Start the agents** in a clone of the demo repo, exactly as on any TFP project
   ([TEAM.md](../TEAM.md)):
   ```sh
   git clone gitlab-tfp-testbed:sonensei-group/tfp-testbed-k8s.git && cd tfp-testbed-k8s
   python tasks.py list                         # the board: tba-scaffold is the first ready task
   python agents.py start 2 --host <yourname>
   python agents.py status
   ```
   The boards are independent: agents on (a) never see (b)'s tasks or TFP's own board. Running both
   at once is fine (one `agents.py` per clone).
4. **See it running:** once the deploy tasks are done, `testbed/up` (in TFP) deploys the latest
   `main` of both repos to DEV/QA/PROD; `testbed/deploy <a|b> <env> <version>` deploys a given commit
   ([bin/README.md](bin/README.md)).

## Keeping the demo repos in sync with TFP

The demo repos carry copies; TFP is the source. When one of these changes in TFP, copy it into both
repos and commit there (one commit per repo, message naming the TFP commit):
- `tasks.py`, `agents.py`, `board.py`, `repos.py`, `.gitignore` (TFP's toolset);
- `AGENTS.md` above `# Project notes` (TFP's task protocol; the project's notes below it stay);
- `testbed/SPEC.md` -> `docs/testbed-spec.md`, `testbed/environments.md` ->
  `docs/testbed-environments.md`;
- `templates/quality/QUALITY.md` -> `docs/QUALITY.md`, `templates/claude-agents/*` -> `.claude/agents/`.

New work for a demo project goes onto that repo's board (`python tasks.py new tba-...` there), not
onto TFP's.

## State

Seeded on 2026-12-07 (task `tb-repos`) from `testbed/project/<a|b>` with the files above and the
first boards (6 `tba-*`, 7 `tbb-*` tasks). The skeleton `.taskcheck` passes on both (it checks the
setup files and the board; `*-scaffold` replaces it with lint and tests). Open: the `.claude/`
files of step 1 (an agent can't write `.claude/` in a headless session).
