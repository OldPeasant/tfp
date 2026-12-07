# Decision log

One entry per decision: `D<n>`, date, decision, why, link to the question it answers. Newest last.
Decisions can be revised by a later entry; old entries stay.

- **D1** (2026-12-03): The next-level work is designed in `docs/next-level/` before any code changes;
  work happens on the `next-level` branch. *Why:* the input asks for discussion results in .md files
  first.
- **D2** (2026-12-03, Q1): **No reference project; TFP stays generic.** It must handle rather different
  kinds of projects, and a project must be able to move between platforms (e.g. GitHub -> GitLab)
  over its lifetime. *Consequences:* all state that matters (board, environments, desired versions,
  gate policies, evidence records) lives in the repo, not in platform features (issues, GitLab
  environments, GitHub deployment protection); platform specifics sit behind adapters
  ([07-portability-and-runtime.md](07-portability-and-runtime.md)). To still test against something
  real, TFP needs its own test bed (Q14).
- **D3** (2026-12-03, Q2): **Target a company setting**: several teams/roles, ops, compliance, on-call.
  *Consequences:* human roles and approvals with separation of duties (whoever or whatever requests a
  PROD change can't approve it), a tamper-evident audit log with retention, and identities that map
  to the company's (SSO) rather than free-text `TASK_OWNER` names (Q15).
- **D4** (2026-12-03, Q3): **Agents run anywhere: laptops, servers, cloud, scaled to the project's
  needs, and the system keeps running when all laptops are closed.** *Consequences:* one sandbox image
  for every location; an agent pool that can be scaled (manually first, by board load later); the ops
  loop and the gatekeeper never depend on a laptop. The git claim protocol already works across
  machines and stays the coordination mechanism.
- **D5** (2026-12-03, answered as "Q4", covers Q5): **Agents may read logs, including PROD logs,
  through the control plane. Redaction must be possible but isn't required on day one.**
  *Consequences:* log access goes through the control plane from the start, with a redaction stage
  per environment (pass-through by default) so it can be switched on without changing agents. Still
  open: whether PROD log content may be sent to the model provider (Q5).
- **D6** (2026-12-03, answered as "Q5", covers Q6): **PROD deploys need human approval at first;
  the policy must allow autonomous agent deploys later. Rollbacks are done by agents autonomously when
  they find an issue grave enough.** *Consequences:* approval is a per-environment, per-kind policy
  setting, not hard-wired; rollback is a separate, pre-approved action with its own guard rails
  ([04-delivery.md](04-delivery.md) "Rollback"); "grave enough" must be defined by humans in policy
  (Q17).
- **D7** (2026-12-03, Q4): **Agents may deploy their feature branch to DEV**, coordinated by a DEV
  lease so agents don't interfere: one holder at a time per DEV slot, visible to everyone, enforced by
  the deployer, released explicitly or automatically, DEV reset to main afterwards
  ([04-delivery.md](04-delivery.md) "DEV leases").
- **D8** (2026-12-03, Q5): **Sending PROD log content to the model provider is acceptable for now**,
  but must be restrictable later without redesign: per-environment `model_data` setting
  (`allowed` | `redacted` | `none`), enforced by the control plane.
- **D9** (2026-12-03, Q17): **Rollback triggers start as simple thresholds** (e.g. error rate x2,
  p95 x1.5 vs. previous version), in a typed trigger list so SLO-based triggers can be added later.
- **D10** (2026-12-03, Q14): **Build two contrasting demo projects as TFP's test bed**, each with
  DEV/QA/PROD; every phase is verified against both.
- **D11** (2026-12-03, Q18): **Agents never write main. `done` opens a merge request that a merge bot
  lands** after check + quality gate. Normally no human approval; deterministic risk rules in the repo
  require one for high-risk or very big changes, and always for changes to control files (policies,
  gate/risk rules, CI, agent settings, TFP itself) ([04-delivery.md](04-delivery.md)).
- **D12** (2026-12-05, Q9): **The board lives on its own branch (`board`) in the same repo.**
  Agents may push to it (never force); `tasks.py` reads and writes it without checking it out. One
  clone, one token, and the code history on main stays free of status churn.
- **D13** (2026-12-05, Q10): **Triage is done by a triage agent whose output a human confirms**, like
  assumptions today. New items wait in `inbox` (not claimable); the triage agent proposes accept
  (with kind, priority, deps), merge into an existing item, or close with reason; a human with the
  `owner` role confirms or rejects.
- **D14** (2026-12-05, Q7): **Gate logic lives in a portable TFP gatekeeper**; the platform only makes
  its verdict binding (protected branches, required checks). No objections.
- **D15** (2026-12-05, Q8): **The audit log is a git audit branch.** Retention is set at project
  setup and can be changed later. The branch is written only by the control plane (agents can't
  push to it) and is append-only (no force push, protected).
- **D16** (2026-12-05, Q15): **Human roles: `owner`, `approver` (per environment), `operator`,
  `developer`**, with separation of duties (whoever requests a PROD change can't approve it).
  *Still open:* where identities come from (Q15 remains open for that part).
- **D17** (2026-12-05, Q20): **The merge risk rules in 04-delivery.md are accepted**, including
  "control files always need a human" and the starting values for "big": 800 changed lines or 30
  files (project-settable).
- **D18** (2026-12-05, Q16): **Unattended agents (servers, cloud) reach the model through a model
  gateway in the control plane** (budgets, usage logs, short-lived tokens, no long-lived key in the
  sandbox). **Laptop agents keep using personal subscriptions.**
- **D19** (2026-12-05, Q11): **Feature flags are left to the project**; TFP doesn't model them.
- **D20** (2026-12-05, Q12): **Preview environments per task are optional**, switched on or off at
  project setup and changeable later; DEV leases (D7) work without them.
- **D21** (2026-12-05, Q13): **Signals for the test bed and first adapters: OpenTelemetry for
  instrumentation, Prometheus for metrics, Loki for logs.**
- **D22** (2026-12-05, Q19): **Test bed shape as suggested:** (a) containerised web service +
  Postgres on Kubernetes (k3d locally, a managed cluster in the cloud), hosted on GitLab; (b) a
  project without Kubernetes (docker compose host or serverless + static frontend), hosted on
  GitHub. Each in its own repo, built with TFP itself. *Still open:* cloud account and budget (Q23).
- **D23** (2026-12-05, Q21): **DEV lease defaults:** maximum hold time 30 min; on release DEV is
  reset to the latest main artifact and its database to the synthetic baseline; number of DEV slots
  configurable per project, default 1.
- **D24** (2026-12-05, Q24): **One project settings file, `tfp/project.yaml`**, written by the
  project setup and listed as a control file, so every later change needs a human (D17). It holds
  audit retention (D15), "big" thresholds (D17), preview environments on/off (D20), DEV slots and
  lease hold time (D23), sensitive paths. An agent can never shorten the audit retention.
- **D25** (2026-12-05, Q25): **Laptop agents' budgets are not enforced.** They use personal
  subscriptions and bypass the model gateway (D18); the laptop runner still reports token usage to
  the board so the dashboard shows the whole picture, but only the gateway enforces limits.
- **D26** (2026-12-07, Q26): **Security updates of dependencies are detected automatically and
  handled as ordinary work items.** Two detection paths: a dependency/vulnerability scanner in CI on
  every build, and the forge's advisories (Dependabot, GitLab dependency scanning) for new advisories
  between builds. Findings go to the `inbox` (D13), never straight to `todo`: the triage agent
  proposes a `bug` (exploitable in this project, or high/critical) or a `chore` (the rest),
  deduplicated by advisory id + package, capped per scan; critical ones are marked urgent so they are
  triaged first. The fix is a normal task (update, full check, normal promotion), no special path.
  *Phasing:* CI scanner -> inbox items in phase 1 (it needs only kinds and the inbox); forge
  advisories as a signal source of the ops loop in phase 5.
- **D27** (2026-12-07): **Building TFP and using TFP stay separate.** The TFP repo is the generic
  toolset. Its branches are unaffected by next-level: `main` holds the released toolset,
  `next-level` holds design notes and board drafts only (no code), and other branches (`paper`, ...)
  go on as before. Next-level features are built on TFP's `main` in small, opt-in steps, so existing
  projects keep working. They are tracked on TFP's own board (`tasks/` on main, unmigrated) or built
  interactively. They are **used** only in project repos: the two demo repos first, real projects
  later. Each installs TFP as SETUP.md describes and has its own board, `board`/`audit` branches
  (D12, D15) and environments. The test bed's spec, harness and per-phase checklist are TFP's test
  equipment and live in the TFP repo under `testbed/`, like `tests/`. The demo apps live in their
  own repos. *Loop:* phase N lands on TFP main -> demo repos update TFP and run the phase-N
  checklist -> problems become TFP tasks.
- **D28** (2026-12-07, review of the phase 0b board draft): **Test bed details as drafted.**
  The demo app is a small "short links" service (create, resolve with a redirect, list, hit stats).
  (a) and (b) implement the same app in different stacks: (a) Python/FastAPI + Postgres on k3d with
  Helm, (b) TypeScript/Node + **Postgres** (not SQLite: one DEV database adapter and one D23 reset
  for now) in docker compose with a static frontend. (b) uses compose, not serverless, until Q23.
  Fault injection (error rate, latency, slow query), switched per environment, is built in from the
  start. *Why:* two languages test the "generic" claim (scanners, build tools, test runners); the
  projects still differ where it matters most, deploy target and forge.
- **D29** (2026-12-07, review of the phase 1 board draft): **Phase 1 details as drafted.**
  Kinds: `feature`, `bug`, `chore`, `infra`, `incident`, `proposal`, `investigation`. `release`
  comes in phase 3, and a missing kind means `feature`. Ranking: `incident` > `bug` = `feature`
  (today's ranking inside) > `investigation` = `infra` > `chore`. A `proposal` is never claimable for
  implementation. First scanner for D26: Trivy, behind an adapter.
