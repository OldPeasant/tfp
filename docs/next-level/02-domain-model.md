# 2. Domain model: the new nouns

Today TFP knows one noun: the **task** (a file in `tasks/`). Continuous DevOps needs a few more.
Proposal, with where each would live:

| Noun | What it is | Lives in | Written by |
|---|---|---|---|
| **Work item** | Today's task, with a `kind` | `tasks/<id>.md` | humans, agents (`tasks.py new`) |
| **Artifact** | An immutable build of one main commit (image digest, package hash) | CI registry; recorded in `releases/` | CI only |
| **Environment** | A place the software runs: DEV, QA, PROD, maybe per-branch previews | `environments/<name>.yaml` (policy + desired version) | humans (policy), promotion (version) |
| **Promotion** | Request to move an artifact into an environment | a commit/merge request changing `environments/<name>.yaml` | agents may request; gatekeeper decides |
| **Evidence** | Proof that an artifact works somewhere: test run, smoke test, soak period, metrics | attestation bound to the artifact digest | CI / deployer / monitors, not agents |
| **Finding** | Something observed that may need work (error rate up, slow query, cost spike) | `findings/<id>.md` or the board's inbox | ops agents, alerting |
| **Feature flag** | not a TFP concept: left to the project (D19) | the project's own flag system | the project |
| **Proposal** | A change that needs a human yes: architecture (ADR), infra cost, data model | `docs/adr/`, or a work item of kind `proposal` | agents, humans |
| **Incident** | Something is wrong in an environment right now | work item of kind `incident`, top priority | alerting, humans |

## Work item kinds (proposal)
| kind | Example | Done means | Extra gate |
|---|---|---|---|
| `feature`, `bug` | today's tasks | verified + check passes + merged | quality gate as today |
| `chore` | tests, small refactors (see `tasks/chore-tier.md`) | as today, on `extras` | none |
| `infra` | change Terraform/Helm/k8s manifests | plan output as evidence, applied on DEV | PROD apply only via promotion |
| `release` | promote artifact X to QA/PROD | the environment runs X and its checks pass | environment policy |
| `incident` | PROD error rate 5% since 14:02 | mitigated (rollback or fix) + follow-up items filed | may preempt other work |
| `proposal` | "split the reporting module into its own service" | a human accepted or rejected it | human decision, always |
| `investigation` | "why is p95 latency up 40% since release 1.12?" | a written finding with evidence, maybe follow-up items | none |

## The board over a long lifetime
A board that never ends raises practical questions the contest setup never had:
- **Archive.** Done/dropped items move to `tasks/archive/<yyyy>/` (or are only kept in history) so
  `tasks/` stays small and `tasks.py` stays fast.
- **Intake and triage.** New items come from many sources. Not everything should be immediately
  claimable: an `inbox` status (proposed, not yet accepted) before `todo`. Decided (D13): a
  **triage agent** reads the inbox and proposes, per item, accept (kind, priority, deps), merge into
  an existing item, or close with a reason; a human with the `owner` role (D16) confirms or rejects,
  like assumptions today. Only confirmed items become `todo`.
- **Priorities that change.** Today `prio` + dependents. With a continuous stream: incidents first,
  then accepted roadmap work, then findings, then chores.
- **Living spec.** SPEC.md becomes a description of the current product (kept true by the tasks that
  change it: "update docs/spec when behaviour changes" as a standard criterion), plus ADRs for
  decisions, plus change requests as work items.
- **Status churn on main.** Today every claim/heartbeat-free status change is a commit on main. Over
  years that is a lot of noise mixed into the code history, and since D11 agents can't write main
  at all. Decided (D12): **the board lives on its own branch `board`** in the same repo; agents push
  to it (never force), `tasks.py` reads and writes it without checking it out.
