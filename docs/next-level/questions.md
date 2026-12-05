# Open questions

Answer in any order. When answered, the question moves to [decisions.md](decisions.md) as `D<n>`.
Answered so far: Q1 (D2), Q2 (D3), Q3 (D4), Q4 (D7), Q5 (D5, D8), Q6 (D6), Q14 (D10), Q17 (D9),
Q18 (D11).

## Board
- **Q9. Board location.** *Now forced by D11:* agents can't write main, but claims, heartbeats and
  status changes are commits. So the board moves to its own branch (e.g. `board`, writable by agents,
  not by force) or its own repo. *Suggestion: own branch in the same repo* (one clone, one token, the
  code history stays clean); `tasks.py` reads and writes it without checking it out.
- **Q10. Intake and triage.** Who turns findings and requests into accepted work: a human product
  owner, a triage agent following written rules, or a triage agent whose output a human confirms (like
  assumptions today)?

## Trust and governance
- **Q7.** *Mostly settled by D2:* gate logic in a portable TFP gatekeeper, the platform only makes its
  verdict binding (04-delivery.md). Objections?
- **Q8. Audit log.** Where (an append-only store, a git log branch, both with periodic export) and what
  retention does a company setup need (e.g. 1 year, 10 years)?
- **Q15. Human roles.** Which roles do we need at minimum? *Suggestion:* `owner` (priorities, triage,
  proposals), `approver` per environment (PROD deploys, policy changes, risky merge requests),
  `operator` (on-call, freeze/hold, rollback), `developer`. Separation of duties: whoever requests a
  PROD change can't approve it. Identities from SSO via the forge?
- **Q20. Merge risk rules (D11).** Are the first rules in 04-delivery.md "From done to main" right?
  In particular: "control files always need a human" (I consider this non-negotiable, otherwise agents
  can switch off their own gates), and starting values for "big" (e.g. 800 lines / 30 files)?

## Runtime
- **Q16. Model access and billing for unattended agents.** Cloud/server agents running 24/7 likely need
  API or enterprise billing rather than personal subscriptions. Through a model gateway in the control
  plane (budgets, usage logs, no long-lived key in the sandbox)? Do laptop agents keep using personal
  subscriptions?

## Delivery
- **Q11. Feature flags** as a first-class TFP concept, or left to the project?
- **Q12. Preview environments** per task: wanted in addition to DEV leases (D7), where the
  infrastructure allows it?
- **Q21. DEV leases (D7) defaults.** Max hold time 30 min, DEV reset to main + synthetic DB baseline
  on release, number of slots configurable per project (default 1). OK?

## Test bed and signals
- **Q13. Signals.** Which monitoring stack for the test bed and first adapters? *Suggestion:
  OpenTelemetry for instrumentation, Prometheus for metrics, Loki for logs: open, run locally, and most
  companies' stacks speak OTel.*
- **Q19. Test bed shape (D10).** *Suggestion:*
  (a) a containerised web service + Postgres on Kubernetes (k3d locally, a managed cluster in the
  cloud), hosted on **GitLab**;
  (b) something without Kubernetes, e.g. a docker compose host or a serverless function + static
  frontend, hosted on **GitHub**.
  One per platform exercises both forge adapters, and moving one of them later tests D2 for real.
  Each in its own repo (realistic), built with TFP itself. Where does the cloud part run (which cloud
  account, budget)?
