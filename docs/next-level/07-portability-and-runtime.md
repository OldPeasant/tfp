# 7. Portability and runtime

Follows from D2 (generic, platform moves possible), D3 (company setting) and D4 (agents anywhere,
scalable, always on).

## Portability: what lives where
Rule: **if losing it in a platform move would hurt, it lives in the repo.**

| Thing | Lives in | Why |
|---|---|---|
| Board, work items, assumptions | repo, branch `board` (D12) | already in the repo today |
| Environments, desired versions, gate policies, SLOs | repo (`environments/`) | the core of delivery; must survive a move |
| Project settings (retention, risk thresholds, previews, DEV slots, sensitive paths) | repo, `tfp/project.yaml`, a control file (D24) | set at project setup, changed only with a human |
| Evidence records (which digest passed what where) | repo or audit store, signed | gates read them; must survive a move |
| Audit log | repo, protected append-only branch `audit` (D15) | compliance retention, set per project |
| CI pipeline definitions | platform-specific files, **generated or thin** | they only call TFP's portable commands |
| Secrets | the platform's or a vault's secret store | never in the repo, never in the sandbox |
| Merge requests / PRs, approvals UI | platform | convenience; the decision is recorded back in the repo/audit log |

So a CI pipeline is a thin wrapper: `tfp build`, `tfp evidence record ...`, `tfp gate check prod`,
`tfp deploy prod`. Moving from GitHub to GitLab means a new thin wrapper and re-entering secrets, not
rebuilding the delivery logic.

## Adapters (contracts TFP defines, projects pick an implementation)
| Adapter | Contract (rough) | First implementations to consider |
|---|---|---|
| **Forge** | protected branches, open/merge a change request, read approvals, webhooks | GitHub, GitLab |
| **CI** | run a job with a given container, report status, scheduled jobs | GitHub Actions, GitLab CI |
| **Artifact registry** | push, resolve digest, sign/attest | OCI registry (works for both) |
| **Deploy target** | deploy digest X to env E, current version, health, rollback | docker compose host, Kubernetes (Helm/kustomize or Argo CD), later serverless/VMs |
| **Metrics** | run a named query over a time range, compare two ranges | Prometheus + OpenTelemetry first (D21), cloud monitoring |
| **Logs/traces** | search with filters, with a redaction stage (D5) | Loki first (D21), Elasticsearch/OpenSearch, cloud logging |
| **Data (DEV)** | query/reset a non-production database | Postgres first |
| **Identity** | who is this human/agent, which roles | SSO/OIDC via the forge or the company IdP |
| **Notify** | tell humans (approval needed, rollback happened) | email, Slack/Teams, forge mentions |

"Rather different types of projects" mostly means different *deploy targets* and *signal sources*;
the rest is shared. Two contrasting test projects (D10) keep the contracts honest.

## Runtime: where things run
| Component | Runs on | Needs |
|---|---|---|
| Dev agents | laptops (in the sandbox container), servers, cloud VMs/containers | sandbox image, git token scoped to non-protected branches, model access |
| Ops agents (reviews, incident analysis) | server/cloud, scheduled or triggered | same sandbox + MCP token for reads |
| Gatekeeper + deployer | CI or a small always-on service | all environment credentials; nothing agent-controlled runs here |
| MCP control-plane server | always-on service | read credentials for metrics/logs/DEV data; audit store |
| Dashboard | anywhere; a hosted read-only instance for the company | read access to the repo + status |

## Agent pool and scaling
- `agents.py` today starts N agents on one machine. Next: **pools**, i.e. "run up to N agents of
  profile P (models, tools, touches) here", on laptops and on servers alike, all coordinated through
  the same git board.
- Scaling at first by a human (`agents.py start 8` on a cloud VM); later a small controller reads the
  board (ready tasks, critical path, budget) and starts/stops cloud agents within limits a human set.
- Budget becomes a first-class limit: tokens/cost per day per project, enforced by the runner (the
  `rate_limit_event` work in `tasks/chore-tier.md` is a first step).

## Secrets the sandbox still needs, and how to keep them harmless
"No secrets for agents" (01-vision principle 2) has two exceptions every agent needs:
1. **Git access**: a token that can push only to non-protected branches (`wip/*`, `status/*`, the
   board) and open merge requests. Main is written only by the merge bot (D11, 04-delivery.md).
   Consequence: claims, heartbeats and other board updates can no longer be commits on main, so the
   board moves to its own branch `board` (D12). The audit branch is not writable by agents (D15).
2. **Model access**: an API key or subscription login. Proposal: the sandbox talks to the model through
   a gateway in the control plane, so the sandbox holds only a short-lived, revocable token, and the
   gateway enforces budgets and logs usage. Decided (D18): unattended agents (servers, cloud) use the
   gateway with API or enterprise billing; laptop agents keep using personal subscriptions, so
   budgets are enforced only for gateway agents (D25); laptop runners still report their token usage
   to the board, so the dashboard shows all usage.

These are *identities with narrow rights*, not project secrets: losing one lets an attacker do what
the agent may do, nothing more.
