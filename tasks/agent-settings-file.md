---
title: Separate settings for agents, so a human's Claude session in the same checkout isn't bound by them
status: in_progress
owner: dell26/agent-3
deps: []
touches: [agents.py,SETUP.md,README.md,.claude,tests/test_agent_settings.py]
prio: 2
lease_until: 2026-12-08T06:50:15Z
---
## Goal

The agents' permission rules (`.claude/settings.json`, passed by `agents.py` with `--settings`) are
also loaded automatically by Claude Code in every human's checkout of the repo, so a human's own
Claude session is bound by rules meant for headless agents (e.g. "agents never push"). Give the
agents their own settings file that Claude Code doesn't load by itself.

## Acceptance criteria
- [x] The agents' rules live in `.claude/agent-settings.json`; `agents.py` passes that file with
      `--settings` (default command), and refuses to start with a clear message if it is missing.
  - verified (2026-12-08 07:32+0100 by dell26/agent-3): python3 -I tests/test_agent_settings.py -> 14 OK (DefaultCmd.test_agent_settings, StartCommand default: --settings .claude/agent-settings.json; missing-file test: exit 'missing .claude/agent-settings.json ...', no clone); TFP's settings moved via git mv to .claude/agent-settings.json
- [x] Agents' `git push` is a hard `deny` again in that file (today it is `ask`, see Notes).
      `.claude/settings.json` no longer carries agent rules (or is removed if nothing else is in it).
  - verified (2026-12-08 07:32+0100 by dell26/agent-3): json of .claude/agent-settings.json -> permissions.deny=['Bash(git push:*)'], no ask; .claude/settings.json removed (git ls-files .claude -> agent-settings.json + agents/); TfpOwnSettings tests pass
- [x] Projects set up before this change keep working: if only `.claude/settings.json` exists,
      `agents.py` uses it and prints a one-line hint to rename it.
  - verified (2026-12-08 07:32+0100 by dell26/agent-3): python3 -I tests/test_agent_settings.py -> legacy tests OK: only .claude/settings.json -> cmd has --settings .claude/settings.json, one-line hint 'git mv .claude/settings.json .claude/agent-settings.json', printed once per start
- [x] SETUP.md step 5 and README describe the new file; the sentence "It also applies to Claude in
      your own clone: from now on you push, Claude commits" is replaced by what is true now.
  - verified (2026-12-08 07:32+0100 by dell26/agent-3): git diff d651efd -- SETUP.md README.md -> step 5 names .claude/agent-settings.json; old 'It also applies to Claude in your own clone' sentence replaced by: Claude Code never loads it, your own sessions aren't bound, legacy fallback; README 'Start agents' describes the file; code-reviewer confirmed
- [x] Test: the command `agents.py` builds uses `agent-settings.json` when present, falls back to
      `settings.json` with the hint, and fails clearly when neither exists.
  - verified (2026-12-08 07:32+0100 by dell26/agent-3): python3 -I tests/test_agent_settings.py -> Ran 14 tests OK (agent-settings used, settings.json fallback + hint, clear failure without either); added to .taskcheck; sh .taskcheck -> CHECK OK
- [~] Evidence: an agent started with `agents.py start 1` against a scratch board is refused a
      `git push` (session log shows the denial), while an interactive session in the same checkout
      is not blocked by the agents' rules.
  - skipped (2026-12-08 07:32+0100 by dell26/agent-3): running claude (directly or via agents.py start) needs approval in this environment, so no live agent session could be started

## Notes

- Interim (2026-12-08, commit "Agent settings: git push from deny to ask"): TFP's own
  `.claude/settings.json` has `git push` under `ask`, so the human's interactive session gets a
  prompt instead of a block. Headless agents are still refused (anything needing approval is
  refused in `-p` mode), but not under `--yolo`. This task restores a hard `deny` for agents.
- In Claude Code a `deny` rule wins over any `allow` at any settings level, which is why a human's
  local or user settings can't lift the agents' `deny` today.
- ASSUMPTION (2026-12-08 07:27+0100 by dell26/agent-3): Removed TFP's own .claude/settings.json entirely (it held only agent rules); --yolo and --cmd/AGENT_CMD are unchanged and don't need the settings file, only the default command checks for it
- ASSUMPTION (2026-12-08 07:27+0100 by dell26/agent-3): Added tests/test_agent_settings.py to .taskcheck (not in touches) so the check runs it; testbed/README.md and testbed/project/README.md still say .claude/settings.json, left for the testbed owners (legacy fallback keeps them working)
- ASSUMPTION (2026-12-08 07:32+0100 by dell26/agent-3): Criterion 6 not run live: relied on the hard deny for Bash(git push:*) in .claude/agent-settings.json (passed with --settings) and on Claude Code not auto-loading agent-settings.json (only settings.json/settings.local.json are); a human should run agents.py start 1 on a scratch board once to confirm
