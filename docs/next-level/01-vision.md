# 1. Vision

## Today
TFP gets a piece of software written in a short time by a team of humans and AI agents:
brief -> SPEC.md -> task board -> agents claim, build, verify, `done` -> main. The board empties,
the project is finished. Operations are at most one task ("deploy so the judges can open a URL").

## Tomorrow
TFP runs a software project for its whole lifetime: features are added, changed and removed again,
the software is deployed to several environments, and what happens in those environments feeds back
into the plan. The loop is:

```
        +-------------------- plan (humans + proposals) --------------------+
        v                                                                   |
   work items --> build & verify --> artifact --> DEV --> QA --> PROD        |
                                                  |      |       |          |
                                                  +------+-------+--> observe (metrics, logs, traces)
                                                                            |
                                                         analyze --> findings / proposals
```

Agents take part in every step, but with very different rights per step (see
[03-trust-and-control.md](03-trust-and-control.md)).

## What stays (the parts of TFP that already fit)
- **Git is the source of truth** for plan and state. It extends naturally: which version runs in
  which environment, and what evidence exists for it, can also live in git (GitOps).
- **Done means verified**, with recorded evidence. Promotion gates are the same idea applied to
  environments instead of tasks.
- **Deterministic machinery enforces, agents propose.** `tasks.py done` already refuses what isn't
  verified; agents can't push to main. The DevOps part generalises this.
- **Assumptions are recorded and reviewed** by humans. Proposals from the operations loop are the
  same mechanism at a larger scale.
- **Humans steer by changing the board** (hold, drop, freeze, new tasks).

## What changes
| Today | Next level |
|---|---|
| A small team for a contest | A company: roles, approvals, compliance, on-call (D3) |
| One-off brief and SPEC.md | A living spec: current state of the product + change requests + ADRs |
| The board empties and the project ends | A continuous backlog with intake from humans, agents and telemetry; done tasks are archived |
| One kind of task | Several kinds of work item (feature, bug, chore, incident, infra change, proposal) with different gates |
| `done` = merged to main | Merged to main is only the start: build, deploy, promote, observe |
| Agents run on laptops, burst for a day | Agents run on laptops, servers or in the cloud, scaled to need; the system keeps running with every laptop closed (D4) |
| Agents have a shell and whatever the laptop has | Agents have no secrets and no production access; everything outside the repo goes through a controlled layer |
| Evidence is reported by the agent itself | For promotions, evidence must come from trusted machinery (CI, the deployer), bound to the exact artifact |

## Guiding principles (proposed)
1. **Agents propose, machinery enforces, humans decide at defined points.** An agent's instructions
   are never the safety mechanism. If something must not happen, there is no credential, network
   route or permission that would let it happen.
2. **No secrets on any agent's machine, and production data only through the control plane.** Not
   "the agent is told not to"; the machine simply doesn't have them. Agents do hold narrow identities
   (git, model access), see 07. PROD logs are readable through the control plane (D5).
3. **Rights depend on the data in an environment, not on its name.** A "DEV" with a copy of
   production data is production for this purpose.
4. **Build once, promote the same artifact.** What runs in PROD is byte-identical to what was tested
   in QA; evidence is attached to the artifact's digest.
5. **Everything that changes state is recorded in git or in an append-only audit log**, so a human can
   always answer "who did what, when, based on which evidence".
6. **TFP defines contracts, projects bring adapters.** TFP will not become a CI/CD system, a
   deployment tool or a monitoring stack. It integrates with GitLab CI / GitHub Actions, Kubernetes /
   VMs / serverless, Prometheus / OpenTelemetry / whatever the project uses, through small adapters.
   Everything that matters lives in the repo, so a project can move between platforms (D2,
   [07-portability-and-runtime.md](07-portability-and-runtime.md)).
7. **Smallest useful step first.** Each phase of the roadmap must be usable on its own.
