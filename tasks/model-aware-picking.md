---
title: Model-aware picking: task difficulty, per-task model, reserve scarce models
status: done
owner: dell26/agent-2
deps: [chore-tier]
prio: 2
lease_until: 
extended: 
releases: 1
difficulty: 3
---
## Goal

Match tasks to models. Each task says how hard it is; the runner runs it on a fitting model, chosen per
task, not per agent. A scarce strong model (e.g. Fable, available to only one team member) is kept for
the hardest tasks and doesn't spend capacity on easy ones, but the critical path never waits for it for long.
All of it is deterministic in `tasks.py` / `agents.py`; agents don't reason about who else could take a task.

## Acceptance criteria

Difficulty
- [x] Tasks have `difficulty: 1|2|3|4` in the front matter (default 2 when missing). Not `level`: `analyze()`
      already uses `level` for the layer in the dependency graph.
      1 = mechanical (Haiku), 2 = normal (Sonnet), 3 = hard (Opus), 4 = needs the best available model (Fable).
  - verified (2026-12-08 09:45+0100 by dell26/agent-2): python3 -I tests/test_model_picking.py (HEAD 85c5797) -> 77 OK; Difficulty.test_default_and_new_flag, test_check_reports_bad_difficulty, Constants.test_difficulty_is_not_the_graph_level pass
- [x] `tasks.py new <id> "<title>" --difficulty N`; `split` subtasks inherit the parent's difficulty unless the
      split file gives a `difficulty:` line per subtask (next to `deps:`).
  - verified (2026-12-08 09:45+0100 by dell26/agent-2): python3 -I tests/test_model_picking.py (HEAD 85c5797) -> 77 OK; Difficulty.test_default_and_new_flag, Split.test_subtasks_inherit_unless_the_file_says, SplitInheritsDefault pass
- [x] Escalation: each `release` (not `--handoff`) and each `redo` raises the difficulty by one (max 4),
      recorded in the task's log line, so a task that failed on Sonnet runs on Opus next. `unhold` doesn't reset it.
  - verified (2026-12-08 09:45+0100 by dell26/agent-2): python3 -I tests/test_model_picking.py (HEAD 85c5797) -> 77 OK; Escalation (3) and EscalationEdges (6: max 4, handoff, redo, unhold) pass
- [x] `list`, `next`, `BOARD.md` and board.html show the difficulty.
  - verified (2026-12-08 09:45+0100 by dell26/agent-2): python3 -I tests/test_model_picking.py (HEAD 85c5797) -> 77 OK (list/next/BOARD.md/board.html difficulty tests); python3 -I tests/test_kinds.py -> 25 OK; npx ng build in dashboard/web -> success, rebuilt dashboard/app bundle identical to committed (git status clean), board.ts renders 'difficulty N'

Per-task model (runner)
- [x] `agents.py start ... --models <list>` (default `haiku,sonnet,opus`) sets the models the agent may use.
      A mapping difficulty -> model lives in one place in `agents.py` and can be overridden with
      `--model-map 1=haiku,2=sonnet,3=opus,4=claude-fable-5-1`.
  - verified (2026-12-08 09:45+0100 by dell26/agent-2): python3 -I tests/test_model_picking.py -> 77 OK; ModelChoice.test_model_map_overrides, SessionModelNames, AgentsStartValidatesModels, RunnerModelMap pass
- [x] After `CLAIMED`, the runner starts the session with `--model <m>`, where m is the model for the task's
      difficulty; if the agent doesn't have that model, the nearest stronger one it has, else its strongest.
      With a custom `--cmd`/`AGENT_CMD` that already contains `--model`, the runner does not add one.
  - verified (2026-12-08 09:45+0100 by dell26/agent-2): python3 -I tests/test_model_picking.py -> 77 OK; ModelChoice (4), SessionModelNames (6), RunnerModels, RunnerFallbackToStronger, RunnerCustomModel, RunnerFullModelNames pass (fake claude records --model argv)
- [x] The runner publishes `models` in its status (`status/<owner>`); `agents.py status` and the dashboard show it.
  - verified (2026-12-08 09:45+0100 by dell26/agent-2): python3 -I tests/test_model_picking.py -> 77 OK; AgentsStatusShowsModels, BoardShowsDifficultyAndModels pass; npx ng build in dashboard/web -> success, bundle identical to committed; agents.ts shows 'models ...' from status

Picking (`ranked()` gets the agent's models; `next`/`claim` without id read them from `AGENT_MODELS`,
which the runner sets; a human without it is treated as having every model, i.e. today's behaviour)
- [x] An agent only sees tasks it can run well: difficulty <= the difficulty of its strongest model + 1
      (Sonnet-only can do up to 3, so nothing stalls when Opus is missing; Haiku-only up to 2).
  - verified (2026-12-08 09:45+0100 by dell26/agent-2): python3 -I tests/test_model_picking.py -> 77 OK; Difficulty.test_weak_agents_only_see_what_they_can_do pass
- [x] Strong models avoid easy tasks: an agent whose weakest model is level k (e.g. `--models fable` -> 4)
      takes tasks with difficulty >= k; if none is ready, k-1; never lower. Among those it prefers the highest
      difficulty, then the usual `(-dependents, prio, id)`.
  - verified (2026-12-08 09:45+0100 by dell26/agent-2): python3 -I tests/test_model_picking.py -> 77 OK; test_fable_only_takes_hard_tasks_hardest_first, test_opus_only_prefers_highest_difficulty, FallbackToKMinus1 (2), HardestFirstThenUsualRank pass
- [x] Reservation: a difficulty-4 task is hidden from agents without a level-4 model while a level-4 agent is
      alive (its status updated within the last 5 min, state not stopped/finished), unless the task has been
      ready for more than 30 min, or it has >= 5 dependents. Both values are constants at the top of `tasks.py`.
      "Ready since" is derived from git (the commit that marked its last dependency done, or its creation).
  - verified (2026-12-08 09:45+0100 by dell26/agent-2): python3 -I tests/test_model_picking.py -> 77 OK; Reservation (4), ReservationExpired, ReservationReadySince*, ReadySinceLatestOfAll, ReservationDependents, ReservationFourDependents, ReservationEdges (7), Constants pass
- [x] With no reservation in play, ranking among eligible tasks is unchanged (`-dependents, prio, id`).
  - verified (2026-12-08 09:45+0100 by dell26/agent-2): python3 -I tests/test_model_picking.py -> 77 OK; Difficulty.test_unset_models_is_the_old_ranking, HardestFirstThenUsualRank.test_default_agent_keeps_the_old_ranking pass
- [x] The chore tier (`chore-tier`) still applies on top: required tasks before chores, whatever the difficulty.
  - verified (2026-12-08 09:46+0100 by dell26/agent-2): python3 -I tests/test_model_picking.py -> 77 OK; ChoresStillLast, ChoreTierOnTop pass; tests/test_chores.py via sh .taskcheck OK
- [x] `claim <id>` by explicit id ignores all of this (humans and agents may still pick deliberately);
      `next` explains hidden tasks in one line, e.g. `2 tasks reserved for fable agents (bob/agent-3)`.
  - verified (2026-12-08 09:46+0100 by dell26/agent-2): python3 -I tests/test_model_picking.py -> 77 OK; test_claim_without_id_follows_the_filter_explicit_id_bypasses_it, test_explicit_claim_bypasses_the_reservation, ReservationEdges.test_next_explains_in_one_line_with_count_and_owners pass
- [x] If every ready task is filtered out for an agent, the runner waits (as for "waiting for dependencies")
      instead of exiting; it never counts as "blocked".
  - verified (2026-12-08 09:46+0100 by dell26/agent-2): python3 -I tests/test_model_picking.py -> 77 OK; RunnerFiltered.test_waits_instead_of_exiting, RunnerReservedWaitsThenTakesIt pass (runner with fake claude)

Guidance and docs
- [x] `AGENTS.md`: set `--difficulty` when creating or splitting tasks, record it with `assume`; don't lower a
      task's difficulty to grab it.
  - verified (2026-12-08 09:46+0100 by dell26/agent-2): python3 -I tests/test_model_picking.py -> 77 OK; DocsGuidance.test_agents_md pass; AGENTS.md has --difficulty/assume/don't-lower guidance
- [x] `TEAM.md`: how a member with a scarce model runs a dedicated agent next to the normal ones:
      `python agents.py start 2 --host bob` and `python agents.py start 1 --first 3 --host bob --models fable`,
      and that both share one subscription limit.
  - verified (2026-12-08 09:46+0100 by dell26/agent-2): python3 -I tests/test_model_picking.py -> 77 OK; DocsGuidance.test_team_md pass; TEAM.md shows start 2 --host bob and start 1 --first 3 --host bob --models fable, shared limit
- [x] Tests: model choice per difficulty (incl. fallback to stronger/strongest), escalation on release/redo,
      fable-only agent skips difficulty 1-2 and falls back to 3, Opus agent skips a difficulty-4 task while a
      fable agent is alive and takes it after 30 min / with >= 5 dependents / when the fable agent's status is
      stale, `AGENT_MODELS` unset = old ranking, explicit `claim <id>` bypasses the filter.
  - verified (2026-12-08 09:46+0100 by dell26/agent-2): python3 -I tests/test_model_picking.py -> 77 OK, all listed scenarios mapped in reviews/model-aware-picking/tests.md; sh .taskcheck (16 py files + test_publish.sh) -> exit 0

## Notes

- Decided by the team lead: strong models should avoid easy tasks; a member with a scarce model runs it as a
  separate agent (`--first`), not mixed into the normal agents.
- Why per-task models: most members have Haiku/Sonnet/Opus, so choosing per task removes most coordination;
  only the scarce model needs cross-agent awareness, which the existing status branches provide.
- Difficulty guesses will be wrong; escalation via release/redo corrects them using data the board already has.
- Assumed, revisit: grace period 30 min, override at >= 5 dependents, the "+1" rule for weaker agents, and the
  CLI name of the Fable model (`claude-fable-5-1`; check `claude --model` aliases).
- Possible follow-up (not in this task): use the `rate_limit_event` numbers from `chore-tier` to step down to a
  cheaper model when an account is over pace.
- extended by dell26/agent-2: Implementation, CR-1..CR-3 fixes, re-review (0 findings) and CR-2/CR-3 regression tests are committed (80211ed); tests/test_model_picking.py: 77 OK. Left: refresh reviews/model-aware-picking/tests.md for the re-run tests (test-writer), run full .taskcheck, record verify for all 17 criteria, write quality.json, then done.
- release by dell26/agent-2: Implementation complete (difficulty, escalation, model-aware ranking/reservation, per-task --model in runner, dashboard, AGENTS.md/TEAM.md). Code review + CR-1..CR-3 fixes + re-review (0 findings) committed; tests/test_model_picking.py 77 OK. The test-writer's re-run report on the final code is committed as reviews/model-aware-picking/tests.md.new (47940d6): move it to tests.md (git mv). Left, no code changes: run .taskcheck (not run this session), record verify for all 17 criteria (none recorded yet; tests.md.new maps each criterion to tests), then done. No docs/QUALITY.md, so no quality.json gate. Releasing because of the session budget, not because of a problem. (difficulty 2 -> 3)
- done by dell26/agent-2: `for f in tests/test_agent_settings.py tests/test_board_branch.py tests/test_skip_touches.py tests/test_sync_merge.py tests/test_assumptions.py tests/test_done_gate.py tests/test_wip_backup.py tests/test_quality_gate.py tests/test_overbudget.py tests/test_chores.py tests/test_extras.py tests/test_chore_runner.py tests/test_board_limits.py tests/test_kinds.py tests/test_board_docs.py tests/test_model_picking.py; do python3 -I "$f" >/dev/null 2>&1 || { echo "FAIL $f"; python3 -I "$f" 2>&1 | tail -30; exit 1; }; done; bash tests/test_publish.sh >/dev/null 2>&1 || { echo "FAIL tests/test_publish.sh"; exit 1; }` passed in 429s on 6a4bba10b; criteria verified 17/17
