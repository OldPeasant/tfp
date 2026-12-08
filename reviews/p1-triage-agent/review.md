# Code Review

Date: 2026-12-08

Task: p1-triage-agent - Triage agent

Scope: committed task changes `git diff 0643ed1..be29412` (tasks.py, agents.py, templates/claude-agents/triage.md, tests/test_triage.py, .taskcheck). Uncommitted working-tree changes (templates/claude-agents/triage.md, tests/test_board_docs.py) were present at review time and are not reviewed.

Requirements:
- `python tasks.py show p1-triage-agent` (acceptance criteria, notes, assumptions)
- Design: `origin/next-level:docs/next-level/boards/phase-1-continuous-board.md`, decision D13 in `origin/next-level:docs/next-level/decisions.md` (as summarized by the parent)
- AGENTS.md (task protocol, evidence rules)
- agents.py module docstring/conventions (stdlib only; Windows/Linux/macOS), `.claude/agent-settings.json`
- Parent instructions: conventions, cross-platform support, security of externally sourced item text, runner loop robustness

Git range:
- Branch: main
- HEAD: be29412ada97388170fad2ab3f9d5b71f540990f
- Base/start: 0643ed1d387973980eea7f02754f9623f5c4e6d4
- Commits reviewed: 1

Summary: 0 P0, 0 P1, 1 P2, 3 P3

## P0 Critical

None.

## P1 High

None.

## P2 Medium

- [ ] **CR-1 | Triage role's tool restriction is not applied; sessions over external text run with full task-agent permissions**
    - File: `agents.py:1081` (`triage_prompt` strips the front matter), `agents.py:1140` (session argv), `templates/claude-agents/triage.md:4`
    - Category: Security
    - Problem: The role file declares `tools: Bash, Read, Glob, Grep` and says the agent must not edit files, but `triage_prompt` discards the front matter and `agent_argv` passes no tool restriction. The session runs with `DEFAULT_CMD` (`--permission-mode acceptEdits` plus `.claude/agent-settings.json`, which allows Edit/Write, `python:*`, `curl:*`, `docker:*`, `kubectl:*`, ...), or with `--dangerously-skip-permissions` under `--yolo`. That is the same capability set as an implementation agent, while this role is the one that processes item text from outside (scanner advisories, ops agents, people). The prompt's "treat it as data" line is the only defence against injected instructions.
    - Why it matters: The acceptance criterion correctly treats the accept/merge/close guard as non-security. However, the role advertises a restriction that is not applied, and a cheap least-privilege restriction is available for the only session type that reads untrusted text. An injected item could make the session run arbitrary `python`/`curl` (exfiltration, board changes through `tasks.py`, which pushes itself). The `git reset --hard` / `git clean` after each session only undoes local edits.
    - Suggested fix: Restrict the triage session's tools when the command is Claude. For example, append `--disallowedTools Edit Write NotebookEdit` (or an `--allowedTools` list built from the role's `tools:` front matter) in `cmd_triage`, or use a dedicated triage settings file without curl/docker/kubectl. Otherwise, drop the `tools:` line and state in the template and the assumptions that the session has full agent permissions until phase 2.

## P3 Low

- [ ] **CR-2 | Stopping the runner (Ctrl-C / SIGTERM) leaves the current triage session running with no timeout**
    - File: `agents.py:1140-1148`
    - Category: Correctness
    - Problem: The session is started with `detached()` (`start_new_session=True` on POSIX, a new process group on Windows). So a Ctrl-C in the runner's terminal does not reach it, and `cmd_triage` installs no SIGTERM/KeyboardInterrupt handler that calls `kill_tree` (unlike `cmd_run`, which does this through `shutdown`, `agents.py:847`). The `--timeout` limit only exists inside `p.communicate(timeout=...)`, so once the runner dies the orphaned Claude session runs without a time limit.
    - Why it matters: The assumption says to run it in the foreground or under nohup. Stopping it then leaves a model session running unattended, which costs tokens and may still write a proposal that races with the next runner start. systemd's default control-group kill hides this, but nohup and a foreground terminal do not.
    - Suggested fix: Wrap the session wait in `try/except (KeyboardInterrupt, SystemExit)` plus a SIGTERM handler that calls `kill_tree(p.pid)` before exiting, mirroring `cmd_run`'s `shutdown`.

- [ ] **CR-3 | An unreadable inbox after a session is counted as a recorded proposal**
    - File: `agents.py:1159-1163`
    - Category: Correctness
    - Problem: `queue = triage_queue(clone, env) or []` turns the "board can't be read" result (`None`, e.g. offline after the session) into an empty queue, so `tid in queue` is false and the item is counted in `done` ("N proposal(s) recorded"). The pass then ends silently, without the "could not read the inbox" message that the top of the loop prints.
    - Why it matters: The pass summary is the runner's only report. It then claims proposals that may not exist, and the read failure goes unlogged.
    - Suggested fix: Keep `None` distinct after the session: log the read failure, don't count the item, and end the pass.

- [ ] **CR-4 | Guard coverage for task-runner sessions is a source-text assertion; timeout path untested**
    - File: `tests/test_triage.py:117-121`
    - Category: Tests
    - Problem: `test_runner_marks_its_sessions` checks that the literal string `os.environ[AGENT_SESSION] = a.name` occurs in agents.py, not that a `cmd_run` session sees the variable. A refactor that keeps the line but moves it after the session spawn, or into a dead branch, would still pass. The triage runner's timeout branch (`kill_tree`, "session timed out") has no test, although the fake-agent harness makes one cheap: a fake agent that sleeps, with `--timeout 1`.
    - Why it matters: Criterion 3 says `agents.py` marks its sessions. For the task runner this is asserted only through the implementation text.
    - Suggested fix: Assert behaviour instead. For example, check `os.environ` after a `cmd_run` setup with the session spawn stubbed, or check the env passed to `Popen`. Also add a fake-agent timeout test for `agents.py triage`.

## Notes (not findings)

- Criteria 1-3 had no `verify` evidence when this review was done. Criterion 4 is marked skipped (`[~]`) with a reason: no real-model run was possible in an unattended session, and the fake-agent run in `tests/test_triage.py::Runner` stands in. A skip with a reason is allowed by AGENTS.md "Evidence". Still, the criterion asks for sensible proposals from a real triage session, and only a human run (`python agents.py triage --once` over a seeded inbox) can provide that evidence.
- The changes in `tasks.py` (guard, `inbox --queue`, URGENT marker) are outside the task's `touches` list; the worker has recorded this as an assumption.
- I checked and found no problem in: urgent ordering (`URGENT_RE` matches scan.py's `URGENT: ` prefix); the queue re-reads after each session so new urgent items go first; already-proposed items get no session; existing tests strip `TASK_*` from the env, so `.taskcheck` run inside an agent session is not broken by the guard; item ids put in the prompt come from `ID_RE`-validated file names, and no item text is put into the prompt; the Windows paths (`detached`, `kill_tree`, no python shim, universal-newline front matter parsing). `python3 -I tests/test_triage.py` -> 11 tests OK.

## Review conclusion

Material issues found; fix before completing the task. CR-1 is the only one with security relevance; CR-2 to CR-4 are low-priority robustness and test improvements.
