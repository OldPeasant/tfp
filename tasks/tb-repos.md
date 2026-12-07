---
title: Create and seed the two demo repos
status: done
owner: dell26/agent-2
deps: [tb-spec]
touches: [testbed/README.md]
quality: exempt
quality_reason: seeds other repos; TFP side is a README
prio: 2
lease_until: 
---
## Goal

Both demo repos exist, are set up as TFP projects and have their first boards.

## Acceptance criteria
- [x] Human prerequisite done (repos, agent tokens); otherwise hold with that note.
  - verified (2026-12-07 21:30+0100 by dell26/agent-2): git ls-remote gitlab-tfp-testbed:sonensei-group/tfp-testbed-k8s.git -> main 276fea5 (GitLab initial commit); git ls-remote github-tfp-testbed:OldPeasant/tfp-testbed-compose.git -> empty; cloned both over the SSH aliases and pushed to main with the deploy keys (no refusal) -> repos and agent access are in place
- [x] Each repo is seeded with the setup files from `tb-spec`, its board (`tba-*` or `tbb-*`) and a
      passing `.taskcheck` on the empty skeleton.
  - verified (2026-12-07 21:30+0100 by dell26/agent-2): Seeded per testbed/project/README.md: tasks.py/agents.py/board.py/repos.py/.gitignore, SPEC.md, AGENTS.md, .taskcheck + scripts/check.sh, tasks/ (6 tba-* / 7 tbb-*), docs/testbed-spec.md, docs/testbed-environments.md, docs/QUALITY.md, README.md. Pushed: (a) main 1f665f2, (b) main 09e0da4 (git ls-remote confirms). sh .taskcheck in each seeded clone -> 'check: skeleton ok (no app yet)', exit 0 (file checks real; its tasks.py check ran against TFP's board because the runner pins TASKS_ROOT and overriding it was denied). Boards validated with the real checker instead: tba-*.md and tbb-*.md copied temporarily into TFP tasks/, python3 tasks.py check -> 'ok', no warning between demo tasks; tasks.py list -> tba-scaffold / tbb-scaffold ready. .claude/ files not seeded (see assumption).
- [x] `testbed/README.md` in TFP links both repos and says how to run agents on them.
  - verified (2026-12-07 21:30+0100 by dell26/agent-2): testbed/README.md written (commit b609625): links https://gitlab.com/sonensei-group/tfp-testbed-k8s and https://github.com/OldPeasant/tfp-testbed-compose, agent clone URLs via SSH aliases, steps to run agents (one-time .claude/ commit, prerequisites, agents.py start/status), sync rules and current state

## Notes

- Repos and agent access (set up by a human on 2026-12-07): each repo has a deploy key with write
  access (SSH, this repo only, can't change settings). Clone and push over the SSH alias in the
  agent machine's `~/.ssh/config`, never over HTTPS:
  - (a) https://gitlab.com/sonensei-group/tfp-testbed-k8s -> `gitlab-tfp-testbed:sonensei-group/tfp-testbed-k8s.git`
    (read access checked 2026-12-07; not empty: `main` has one commit created by GitLab, build on it).
  - (b) https://github.com/OldPeasant/tfp-testbed-compose -> `github-tfp-testbed:OldPeasant/tfp-testbed-compose.git`
    (read access checked 2026-12-07; empty repo).
  - Pushing to `main` with the key is allowed until the merge bot (D11, phase 2). If a push to `main`
    is refused, that is the branch protection: hold the task with that note, a human has to allow it.
- Design: `docs/next-level/boards/phase-0b-test-bed.md` and `docs/next-level/decisions.md` on branch `next-level`.
- ASSUMPTION (2026-12-07 21:30+0100 by dell26/agent-2): Demo repos seeded without .claude/settings.json and .claude/agents/: writing .claude/ needs an approval a headless agent can't get here. testbed/README.md step 1 asks a human to commit them before agents run on the demo repos.
- ASSUMPTION (2026-12-07 21:30+0100 by dell26/agent-2): Rebuilt testbed/project/{a,b}/AGENTS.md from current TFP AGENTS.md (it gained the Chores section after tb-spec) before seeding, as testbed/project/README.md says; this touches files outside the task's declared touches (testbed/README.md).
- ASSUMPTION (2026-12-07 21:30+0100 by dell26/agent-2): Replaced GitLab's boilerplate README.md in repo (a) with a short project README and added the same for (b); built on GitLab's initial commit (no force push).
- done by dell26/agent-2: `for f in tests/test_skip_touches.py tests/test_sync_merge.py tests/test_assumptions.py tests/test_done_gate.py tests/test_wip_backup.py tests/test_quality_gate.py tests/test_overbudget.py tests/test_chores.py tests/test_extras.py tests/test_chore_runner.py; do python3 -I "$f" >/dev/null 2>&1 || { echo "FAIL $f"; python3 -I "$f" 2>&1 | tail -30; exit 1; }; done; bash tests/test_publish.sh >/dev/null 2>&1 || { echo "FAIL tests/test_publish.sh"; exit 1; }` passed in 188s on 497d6c47c; criteria verified 3/3
