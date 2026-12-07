# TFP next level: from "build it fast" to "develop and run it continuously"

Discussion notes for the next big version of TFP. Nothing here is implemented yet; this folder is
where we think it through before writing code. Status of every statement: **proposal** until it
appears as *decided* in [decisions.md](decisions.md).

| File | What it covers |
|---|---|
| [00-input.md](00-input.md) | The original ideas, verbatim |
| [01-vision.md](01-vision.md) | What changes, what stays, guiding principles |
| [02-domain-model.md](02-domain-model.md) | The new nouns: work items, artifacts, environments, releases, evidence, findings |
| [03-trust-and-control.md](03-trust-and-control.md) | Who may do what where; secrets; production data; the control plane (MCP and GitOps) |
| [04-delivery.md](04-delivery.md) | Build once, promote through DEV -> QA -> PROD, gates and evidence |
| [05-operations-loop.md](05-operations-loop.md) | Metrics and telemetry -> findings -> tasks; incidents; improvement proposals |
| [06-roadmap.md](06-roadmap.md) | Proposed phases, smallest useful steps first |
| [07-portability-and-runtime.md](07-portability-and-runtime.md) | Platform independence (GitHub <-> GitLab), adapters, where agents run, scaling |
| [boards/](boards/) | Task board drafts per phase, for review before they become real boards |
| [questions.md](questions.md) | Open questions, numbered `Q<n>`, to be answered by humans |
| [decisions.md](decisions.md) | Decision log, numbered `D<n>`: what was decided, when, why |

How we work on it: answer or challenge a question in `questions.md` (in chat is fine), and the answer
moves to `decisions.md` and is folded into the topic file. When the open questions of a phase in the
roadmap are answered, that phase becomes a task board like any other TFP project.

## How we work (D27)
| Repo | Role | Branches |
|---|---|---|
| TFP (this repo) | the toolset; also `testbed/` (spec, harness, per-phase checklist) | `main` = released toolset, `next-level` = design notes only, others (`paper`, ...) unaffected |
| demo repos (a) [tfp-testbed-k8s](https://gitlab.com/sonensei-group/tfp-testbed-k8s) (GitLab), (b) [tfp-testbed-compose](https://github.com/OldPeasant/tfp-testbed-compose) (GitHub) | projects that **use** TFP next-level | their own `main`, `board`, later `audit` |
| real projects, later | the same as the demo repos | the same |

- **Build** next-level on TFP's `main` in small, opt-in steps (existing projects keep working),
  tracked on TFP's own board (`tasks/` on main) or built interactively. No code on `next-level`.
- **Use** it only in the project repos. When a phase lands, the demo repos update TFP and run the
  phase's checklist in `testbed/VERIFY.md` (D10). Problems found there become TFP tasks.

## Where we stopped (2026-12-07)
- Decisions D1-D29 in [decisions.md](decisions.md). D26: security updates, D27: how we work,
  D28/D29: the decisions in the board drafts.
- Open in [questions.md](questions.md): Q15 (identities) and Q23 (cloud account/budget). Both are
  needed only by phase 3.
- Board drafts reviewed and their decisions confirmed:
  [boards/phase-0b-test-bed.md](boards/phase-0b-test-bed.md),
  [boards/phase-1-continuous-board.md](boards/phase-1-continuous-board.md).
- Next: create the TFP-side tasks (`tb-*`, `p1-*`) on TFP's board (`tasks/` on main) with
  `tasks.py new`. The two demo repos exist (created empty 2026-12-07); still missing: an agent
  token per repo. The `tba-*`/`tbb-*` tasks go on their boards in `tb-repos`.
- To resume in a new session: "Continue the next-level discussion in docs/next-level/: read README.md,
  decisions.md, questions.md and boards/, then go on with the review."
