# 4. Delivery: environments, promotion, gates

## From `done` to main: merge requests (D11)
Agents can't write main. `tasks.py done` runs the check as today, then opens a merge request; a
**merge bot** lands it if the check passes on the merged result, the quality gate (reviews) is
satisfied, and no risk rule asks for a human. Normally no human is involved.

**Risk rules are deterministic and live in the repo**, never the agent's own judgement (an agent
can't declare its change "low risk"). First, simple version (like the rollback thresholds, D9):
| Rule | Why |
|---|---|
| The change touches **control files**: environment policies, gate/risk rules, `tfp/project.yaml` (D24), CI definitions, `.claude/` settings, AGENTS.md, CODEOWNERS, `tasks.py`/TFP itself | otherwise an agent could switch off the gates that govern it. **Always human, no exception.** |
| The change touches **sensitive paths** the project lists: auth, payments, migrations, infra | high impact |
| The change is **big**: more than N changed lines or M files (project-set, default 800 / 30, D17) | "really big changes" |
| The work item is `kind: proposal` or marked `risk: high` by a human | explicit |
| An independent review agent (run by the merge bot, not by the author's session) flags a severe finding | catches what paths don't |

These rules are decided (D17). A human approval request names the rule that fired. The merge request also records what landed and
why, which the audit log (D15) references.

## Flow (proposal)
1. A work item is `done` -> its merge request is landed on main by the merge bot (D11).
2. CI builds an **artifact** from that main commit: an image or package with a digest. Build once;
   nothing is rebuilt for a later environment. Configuration differs per environment, the artifact
   doesn't.
3. CI records the artifact in `releases/` (or the control plane's store): digest, commit, the tasks it
   contains (from the commits since the previous artifact), test results as evidence.
4. **DEV** follows main automatically (continuous deployment) or on request. After deploy, the
   deployer runs the smoke tests and records the result as evidence for that digest.
5. **Promotion to QA**: a change to `environments/qa.yaml` (agent or human), merged only if the gate
   holds, e.g. "smoke tests passed on DEV for this digest". After deploy: integration tests, maybe e2e.
6. **Promotion to PROD**: same, gate e.g. "integration tests passed on QA + no new error types in QA
   for 30 min + a human approved". After deploy: smoke tests, then a watch period comparing error rate
   and latency with the previous version; automatic rollback if they degrade (D6, "Rollback" below).

## Gates as policy files in git
Example (format to be decided):
```yaml
# environments/prod.yaml
version: sha256:4f1c...        # desired artifact; changed by promotions
data: real                     # decides what agents may read (03-trust-and-control.md)
promote_from: qa
requires:
  - evidence: integration-tests   # produced by CI on qa for this digest
  - evidence: smoke-tests
    in: qa
  - soak: 30m                     # ran in qa at least this long without new error types
  - approval: human               # at first; maybe later only for some kinds of change
after_deploy:
  - smoke-tests
  - watch: { for: 15m, compare: previous, rollback_on: [error_rate_x2, p95_latency_x1.5] }
```
Who evaluates it: a portable TFP **gatekeeper** command (`tfp gate check prod`) that runs as a CI job
on whichever platform the project uses, reading the policy and the evidence records from the repo.
The platform's own features (protected branches, required checks, approval rules) are used to make
the gatekeeper's verdict binding, but the logic doesn't live there, so a move from GitHub to GitLab
keeps it (D2, D14). `approval: human` is a policy line, so moving to autonomous PROD deploys later is a
policy change per environment and per kind of change, not a code change (D6).

## Rollback (D6: agents roll back autonomously)
Rollback is a separate action from promotion, pre-approved by policy, with guard rails that make it
safe to grant without a human:
- **Target is fixed:** only the environment's *last known-good* digest (the previous version that
  passed its watch period). An agent can't pick an arbitrary version, so "rollback" can't be misused to
  deploy something untested.
- **Reason is required and recorded:** the triggering evidence (metric query + values, or error
  signature) goes into the audit log and an `incident` work item is opened automatically.
- **"Grave enough" is defined by humans** in the environment policy as rollback triggers, e.g. SLO
  breach, error rate x2 vs. previous version, a new crash signature affecting > N% of requests.
  Decided (D9): simple thresholds first; the trigger list is a typed list in the policy, so SLO-based
  triggers can be added later as a new trigger type.
  Two paths: the deterministic watch rule fires (no agent involved), or an ops agent finds an issue
  and calls the rollback action citing evidence that meets a trigger. The control plane checks the
  evidence against the policy before executing.
- **Rate-limited:** e.g. at most one automatic rollback per environment per hour, and none back past
  the last known-good; after that a human is needed (stops flapping and limits what a prompt-injected
  agent could do).
- **Humans are notified** immediately, and the rolled-back version is blocked from re-promotion until
  a new artifact or a human clears it.
- **Schema compatibility is a precondition:** rollback works only if the previous version runs on the
  current schema, so expand/contract migrations become a mandatory project rule (see below).

## DEV leases: sharing DEV between agents (D7)
Agents may deploy their feature branch to DEV to test it before `done`. So they don't overwrite each
other, DEV (or each DEV slot) is taken with a **lease**, the same mechanism as task claims:
- `tasks.py env claim dev --for <task>`: atomic (git push race, like `claim`); prints `CLAIMED` or who
  holds it and since when. Only the lease holder's deploy requests are accepted: the deployer checks
  the lease, so it is enforced, not just polite.
- The lease names the task and is renewed by the runner's heartbeat. It ends with
  `tasks.py env release dev`, or automatically when the task is done/released/held, when the lease
  expires (agent died), or after a maximum hold time (default 30 min, D23) so nobody hogs DEV.
- Others can `env wait dev` (queue, first come first served; incidents and fixes for a broken main
  jump the queue). The dashboard shows holder, task, deployed branch, time left, queue.
- **On release DEV is reset to main** (latest main artifact) and its database to the synthetic
  baseline, because a feature branch may have migrated the schema or written test data. Then the next
  agent starts from a known state.
- **Slots:** default 1; a project can configure several (`dev-1..dev-n`, D23) to reduce waiting; `claim dev` takes any
  free one. Preview environments per task are the extreme case: optional, switched on at project
  setup where the infrastructure allows it (D20).
- Evidence from a feature-branch deploy counts for the task's criteria, not for promotion: only main
  artifacts are promoted to QA/PROD.

## What TFP itself would add
- `tasks.py env` / `release` commands: list environments, what runs where, evidence per artifact,
  request a promotion (creates the commit or merge request), show why a gate is closed.
- Dashboard: an environments lane (DEV/QA/PROD with versions, the tasks they contain, gate status).
- Task linking: "which environment has my feature?" is answered from artifact -> commits -> tasks.
- A work item can have criteria that require an environment: "smoke test `checkout` passes on DEV".
  Its evidence then comes from the control plane, not from the agent.

## Things that get hard and need decisions
- **Database migrations** are the classic blocker for "build once, promote, roll back". Rollback of
  code is easy, of schema isn't. With autonomous rollback (D6) this is no longer optional:
  expand/contract migrations as a project rule, checked in review and ideally by a test that runs the
  previous version against the new schema; a rollback never rolls back the schema.
- **Feature flags** decouple deploy from release and make many promotions low-risk. Decided (D19):
  left to the project; TFP doesn't model them.
- **Preview environments per branch/task**: the scalable version of DEV leases (one environment per
  task, no waiting), but costs infrastructure. Decided (D20): optional, a project setup setting that
  can be changed later; DEV leases work without them.
- **Several deployables** (backend, frontend, workers, mobile app) with independent versions and
  compatibility between them.
