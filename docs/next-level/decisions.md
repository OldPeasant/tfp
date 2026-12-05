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
