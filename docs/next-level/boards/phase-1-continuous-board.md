# Board draft: phase 1, continuous board

**Status: on the board** (TFP main, 2026-12-07, commit 29c0568; the `tba-*`/`tbb-*` tasks go on the demo repos' boards in `tb-repos`). The task files on main are authoritative from now on.

*Original draft:* When approved, these become tasks on TFP's own board (`tasks/` on
main), next to the existing `chore-tier` and `model-aware-picking`. They use the `tasks.py split` file
format.

Building versus using (D27): every task here changes the toolset on TFP's `main`, in opt-in steps.
TFP's own board stays on main (unmigrated). The new features are used and verified only in the demo
repos (`p1-verify`).

Goal of the phase (06-roadmap): TFP works for a project that never ends. That takes work item kinds,
an inbox with triage (D13), the board on its own branch (D12), an archive, priorities across kinds,
a living spec with ADRs, and security findings flowing into the inbox (D26).

What is not in phase 1: agents still push main through `done` as today. Merge requests and the merge
bot (D11) come in phase 2. Human roles (D16) aren't enforced yet: "a human confirms" means a person
runs the command, as with `assumptions` today. Identities are open in Q15.

Order and conflicts. On the board, `p1-priorities` and `p1-archive` were chained after `p1-inbox`
only to serialize changes to `tasks.py`. Almost every task touches `tasks.py`, so the deps below serialize the risky
ones. `p1-board-branch` goes first because it changes how everything else reads and writes the
board. `chore-tier` already introduces `kind: chore`, so `p1-kinds` builds on it instead of competing
with it.

Decided (D29, 2026-12-07):
1. **Kinds in phase 1:** `feature`, `bug`, `chore`, `infra`, `incident`, `proposal`,
   `investigation`. `release` waits for phase 3, because a promotion has no meaning before
   environments exist. Items without a `kind` count as `feature`, so existing boards keep working.
2. **Ranking across kinds:** `incident` > `bug` and `feature` (today's ranking inside) >
   `investigation` and `infra` > `chore` (chore-tier rules). A `proposal` is never claimable for
   implementation: an agent may draft it, and a human accepts or rejects it.
3. **Scanner for `p1-dep-scan`:** Trivy (dependencies and container images, many languages, both
   forges), behind a small adapter, so a project can use osv-scanner or the forge's scanner instead.

---

## p1-board-branch: Board on its own branch
Goal: The board lives on branch `board` (D12). `tasks.py` reads and writes it without checking it
out, so main holds code only.
- [ ] All board reads (`list`, `next`, `status`, `graph`, ...) read `tasks/` from `origin/board`.
      All writes (`claim`, `verify`, `assume`, `done`, ...) commit to `board` with git plumbing
      (no checkout) and push without force, keeping today's compare-and-swap and LOST RACE behaviour.
- [ ] `done` still merges and pushes the code to main as today. Only the status change goes to
      `board`.
- [ ] `tasks.py board init` moves an existing project's `tasks/` from main to a new `board` branch
      in one commit on each side. The runner, `board.py` and the dashboard read from `board`.
- [ ] Projects that haven't migrated keep working unchanged (board on main), detected
      automatically.
- [ ] Tests: concurrent claims on `board` (one wins), a migration round-trip, an unmigrated project.

## p1-kinds: Work item kinds
deps: chore-tier, p1-board-branch
Goal: Every item has a `kind` that drives ranking, display and later gates.
- [ ] `kind:` front matter with the phase 1 kinds. `new --kind <k>`; `--chore` stays as an alias.
      Unknown kinds are refused, and a missing kind means `feature`.
- [ ] `list`, `status`, `BOARD.md` and the dashboard show the kind and can filter by it.
- [ ] Templates per kind (e.g. `investigation` requires a written finding with evidence, `incident`
      requires follow-up items) as starting criteria for `new`.

## p1-priorities: Ranking across kinds
deps: p1-inbox
- [ ] `ranked()` orders by kind class first (decision 2 above), then by today's rules inside the
      class. Chore rules from `chore-tier` still apply.
- [ ] `incident` items are offered before anything else, also to a runner that is waiting on deps.
- [ ] `proposal` items are never offered for implementation.
- [ ] Tests cover each rule.

## p1-inbox: Inbox status and human confirmation
deps: p1-kinds
Goal: New items from outside the plan wait in `inbox` until a human confirms them (D13).
- [ ] `tasks.py propose <id> "<title>" [--kind] [--source <text>] [--signature <s>]` creates an
      `inbox` item. Inbox items are never offered by `next` or `claim`.
- [ ] A proposed signature that matches an open or recently closed item does not create a new item.
      It adds an occurrence to the existing one (dedup, D26 / 05-operations-loop "Finding floods").
- [ ] A triage proposal is stored on the item: accept (kind, prio, deps), merge into `<id>`, or
      close with a reason.
- [ ] Humans run `tasks.py inbox` (list with proposals), `accept <id>` (optionally overriding the
      proposal), `merge <id> <into>` and `close <id> --reason`. Closed items keep their reason, and
      dedup honours it.
- [ ] Dashboard and `BOARD.md` show the inbox separately, with its size.

## p1-triage-agent: Triage agent
deps: p1-inbox
Goal: An agent that reads the inbox and writes proposals. It never accepts anything itself.
- [ ] `agents.py` can start a triage runner (one role, one prompt) that processes inbox items without
      a proposal, using the board, SPEC and recent history, and records a proposal per item.
- [ ] Items marked urgent (e.g. critical advisories) are triaged first.
- [ ] `accept`, `merge` and `close` refuse to run inside an agent session (`agents.py` marks its
      sessions with an environment variable). This is a guard against mistakes, not security:
      real enforcement comes with the sandbox (phase 2) and roles (phase 3).
- [ ] Evidence: a run over a seeded inbox of at least 5 items (a duplicate, a no-action item, a
      real bug) gives sensible proposals, recorded.

## p1-archive: Archive of finished items
deps: p1-priorities
- [ ] `done` and `dropped` items older than N days (project setting, default 30) move to
      `tasks/archive/<yyyy>/` on `board`, through `tasks.py archive` and automatically on `done`.
- [ ] Deps on archived items still resolve as done. `list --all` includes the archive, and the
      default `list` doesn't.
- [ ] Timing check: `next` on a board with 2000 archived items is no slower than on an empty archive
      (measured and recorded).

## p1-living-spec: Living spec and ADRs
deps: p1-kinds
Goal: SPEC.md describes the product as it is now. Decisions are recorded as ADRs.
- [ ] Project templates get `docs/adr/` with an ADR template, and SPEC.md guidance ("describes the
      current product; change it in the task that changes the behaviour").
- [ ] `feature`, `bug` and `infra` templates get the standard criterion "SPEC.md / ADR updated, or
      not affected (say why)".
- [ ] `proposal` items produce an ADR draft. Accepting the proposal marks the ADR accepted.
- [ ] AGENTS.md: short section on the living spec and ADRs.

## p1-dep-scan: Security findings into the inbox
deps: p1-inbox
Goal: D26, phase 1 part: dependency scanner results become inbox items automatically.
- [ ] `python scan.py import <report>` (a separate script; TFP has no `tfp` CLI yet) reads scanner output (Trivy JSON first, behind an adapter) and
      proposes one inbox item per advisory and package, with signature `<advisory>:<package>`, a
      suggested kind (`bug` for high/critical, otherwise `chore`) and an urgent mark for critical.
- [ ] At most N new items per run (project setting, default 10). The rest are reported in the
      summary, not dropped silently.
- [ ] Re-running on the same report creates nothing new (dedup through `p1-inbox`).
- [ ] CI snippets for GitHub Actions and GitLab CI that run the scan and the import (thin: they call
      the command only).
- [ ] Verified on both test bed projects (`tba-ci`, `tbb-ci`) with a deliberately outdated
      dependency.

## p1-verify: Phase 1 verified on the test bed
deps: p1-priorities, p1-triage-agent, p1-archive, p1-living-spec, p1-dep-scan, tb-verify
Goal: D10: the phase works on both demo projects, not only on TFP's own board.
- [ ] `testbed/VERIFY.md` phase 1 section written: migrate the board, run agents, feed the inbox
      (scanner + manual), triage, accept, archive.
- [ ] Run on both demo repos, results recorded as evidence.
