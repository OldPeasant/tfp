# Test Report

Date: 2026-12-08

Task: p1-triage-agent - Triage agent

Scope: base 0643ed1d387973980eea7f02754f9623f5c4e6d4 .. HEAD 6fdb15e72077af2bd84b897c9281552aceada5a5
(task-owned commits 0ab5b19 - the rebased be29412 named by the parent - and 6fdb15e; the other commits in the
range only touch `tasks/*.md` board state). Production files: `tasks.py`, `agents.py`,
`templates/claude-agents/triage.md`. Uncommitted input: only my change to `tests/test_triage.py`
(sha256 58893afd2c2c8a6c4f3a228f4d74f0f92d5970d9a5f7e794371e305909718540).

Requirements:
- Acceptance criteria of p1-triage-agent (`python tasks.py show p1-triage-agent`), including its recorded assumptions
  (urgent = title starts with URGENT; order urgent, then occurrences, then id; marker TASK_AGENT_SESSION;
  runner is `agents.py triage [--once]` in its own clone)
- AGENTS.md (Evidence rules), parent instructions (tests only in tests/test_triage.py, stdlib unittest, no real Claude)

## Test files changed

- `tests/test_triage.py`

## Tests added or updated

Count: 12 new tests (11 existing kept unchanged; the fake agent script got two extra behaviours, "slow" and "dirty",
triggered only by new items).

- `UrgentAndQueueUnits.test_is_urgent_only_for_a_leading_urgent_word` - case-insensitive, leading spaces; not for URGENT mid-title or `URGENTLY`
- `UrgentAndQueueUnits.test_queue_order_and_filter` - urgent first (then occurrences, then id), tie on occurrences by id, whitespace-only proposal still queued, proposed and non-inbox items excluded
- `UrgentAndQueueUnits.test_queue_empty`
- `GuardEdges.test_whitespace_only_variable_is_no_session` - human `accept` works when the variable is only spaces
- `GuardEdges.test_refusal_names_the_session_and_points_to_triage`
- `GuardEdges.test_refusal_comes_before_argument_checks` - unknown id / merge into itself / empty reason still say REFUSED in a session
- `GuardEdges.test_inbox_and_queue_still_work_in_agent_session`
- `Runner.test_session_timeout_is_stopped_and_other_items_continue` - `--timeout 3`, hanging session killed, next item triaged, no proposal for the hung one
- `Runner.test_session_leftovers_are_discarded_and_never_pushed` - session leaves a local commit, an edited tracked file and an untracked file; clone is reset to origin, nothing stray reaches the remote
- `Runner.test_second_run_reuses_the_clone_and_only_triages_new_items`
- `Runner.test_no_origin_remote_refuses_to_start`
- `RunnerQueueHelper.test_unreadable_board_gives_none` - `agents.triage_queue` returns None when `tasks.py inbox --pull --queue` fails

## Requirement coverage

| Requirement | Tests | Command | Result |
|---|---|---|---|
| 1. `agents.py` starts a triage runner (one role, one prompt) that processes inbox items without a proposal and records a proposal per item | `Runner.test_seeded_inbox_gets_one_proposal_per_item_urgent_first`, `Runner.test_item_without_proposal_is_tried_once_per_pass`, `Runner.test_already_triaged_items_get_no_session`, `Runner.test_second_run_reuses_the_clone_and_only_triages_new_items`, `Runner.test_session_timeout_is_stopped_and_other_items_continue`, `Runner.test_session_leftovers_are_discarded_and_never_pushed`, `Runner.test_no_origin_remote_refuses_to_start`, `RunnerQueueHelper.test_unreadable_board_gives_none`, `Prompt.*` | `python3 -I tests/test_triage.py` | Pass (with a scripted fake agent, not Claude; whether the role prompt makes a real model use board/SPEC/history is not proven by these tests) |
| 2. Urgent items are triaged first | `Queue.test_urgent_first_then_most_seen_and_only_untriaged`, `UrgentAndQueueUnits.*`, `Runner.test_seeded_inbox_gets_one_proposal_per_item_urgent_first` (first session is the URGENT item) | `python3 -I tests/test_triage.py` | Pass |
| 3. `accept`, `merge`, `close` refuse inside an agent session (env var set by agents.py) | `HumanOnly.*`, `GuardEdges.*`, `Runner.test_seeded_inbox_gets_one_proposal_per_item_urgent_first` (fake agent's `accept` gets REFUSED; sessions carry `TASK_AGENT_SESSION=triage`) | `python3 -I tests/test_triage.py` | Pass. `cmd_run` setting the variable is only checked by a source grep (`HumanOnly.test_runner_marks_its_sessions`), not by running a task runner |
| 4. Evidence: real run over a seeded inbox of at least 5 items gives sensible proposals | none (the fake-agent run over 5 items, a duplicate, a no-action and a real bug, exercises the mechanics only) | - | Not run: needs a real Claude session, not available here |
| Existing inbox behaviour not broken | `tests/test_inbox.py` (81 tests) | `python3 -I tests/test_inbox.py` | Pass (1 skipped, pre-existing) |
| Role template doc check changed by 6fdb15e | `tests/test_board_docs.py` | `python3 -I tests/test_board_docs.py` | Pass (14 tests) |

## Focused test execution

Command:

`python3 -I tests/test_triage.py`

Result:

Pass - 23 tests, OK (about 15 s)

## Full test execution

Command:

`python3 -I tests/test_inbox.py` and `python3 -I tests/test_board_docs.py`

Result:

Pass - 81 tests OK (skipped=1); 14 tests OK. The rest of the suite was not run by me (see .taskcheck).

## .taskcheck

Result:

Not run: running `bash .taskcheck` was denied by the permission system in this helper session. The parent must
run it (it now includes `tests/test_triage.py`).

## Bugs found

None.

## Coverage

Status: unavailable - no coverage tool is configured for this repository and the `coverage` module is not
installed (`python3 -c "import coverage"` -> ModuleNotFoundError). Installing it is outside this helper's authority.

Metric: whole-file coverage of task-changed production files.
Changed-line coverage: not measured.

Evidence:
- Task id, immutable base, measured HEAD, and task-owned commits/file-scope source: p1-triage-agent; base 0643ed1d387973980eea7f02754f9623f5c4e6d4; HEAD 6fdb15e72077af2bd84b897c9281552aceada5a5; commits 0ab5b19 and 6fdb15e, scope given by the parent and checked with `git diff --stat 0643ed1..HEAD`
- Source/test snapshot identifier (including uncommitted inputs): HEAD 6fdb15e plus `tests/test_triage.py` sha256 58893afd2c2c8a6c4f3a228f4d74f0f92d5970d9a5f7e794371e305909718540
- Exact included files; renamed/deleted/excluded files and reasons: in scope `tasks.py`, `agents.py`, `templates/claude-agents/triage.md` (prompt text, not executable); excluded `.taskcheck` (check config), `tests/*`, `tasks/*.md` (board state)
- Provider/version, command, working directory, and test selection: none available
- Run start/completion time and exit status: N/A, no coverage run
- Generated report paths and report hashes/run identifier: none
- Evidence outputs are fresh and inputs stayed unchanged: N/A
- Final run after latest test additions and production fixes: no coverage run; tests were run on the final snapshot above

| Changed file | Statements | Branches | Functions | Lines |
|---|---:|---:|---:|---:|
| `tasks.py` | N/A (not measured) | N/A | N/A | N/A |
| `agents.py` | N/A (not measured) | N/A | N/A | N/A |

Manual review of the changed code instead of measured coverage:

| File and uncovered lines/branch locations | Required behavior or risk | Action/test added or reason left uncovered |
|---|---|---|
| `agents.py` `cmd_triage`: clone creation when `<repo>-agents/triage` is the default path (no `--clone`) | runner setup | Not tested: would write next to the real repo's parent; the `--clone` path runs the same clone code |
| `agents.py` `cmd_triage`: `python` shim when no `python` on PATH | portability | Not tested: depends on the host PATH |
| `agents.py` `cmd_triage`: loop without `--once` (sleep `--interval`) | continuous mode | Not tested: endless loop; one pass is covered with `--once` and two consecutive runs |
| `agents.py` `cmd_triage`: `default_cmd`/`--yolo` command choice | command selection | Not tested: shared with `cmd_run`, covered by other suites; tests use `--cmd` |
| `agents.py` `cmd_run`: sets `TASK_AGENT_SESSION` | criterion 3 for task runners | Only a source grep; a running task runner is not exercised here |
| `tasks.py` `cmd_inbox` URGENT marker | criterion 2 display | Covered by `Queue.test_urgent_first_then_most_seen_and_only_untriaged` |

## Unable to test

- Criterion 4: a real Claude triage run over a seeded inbox (proposal quality). Needs a real agent session; the parent should `verify --skip` with this reason or run it where Claude is available.
- Whether a real model follows the role prompt (reads board, SPEC, history; treats item text as data). Not testable with a fake agent.
- Coverage measurement: no tool installed/configured.
- `.taskcheck`: denied in this session; the parent must run it.

## Summary

Tests added and focused validation passed (test_triage 23/23, test_inbox 81 OK, test_board_docs 14 OK); no
production defects found. Coverage could not be measured (no tool), `.taskcheck` was not run by this helper, and
criterion 4 (real Claude run) remains unverified and needs follow-up by the parent.
