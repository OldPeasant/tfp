# Board draft: phase 0b, test bed

**Status: on the board** (TFP main, 2026-12-07, commit 29c0568; the `tba-*`/`tbb-*` tasks go on the demo repos' boards in `tb-repos`). The task files on main are authoritative from now on.

*Original draft:* Nothing here is on a board yet. When approved, each section becomes a
task. They're written in the `tasks.py split` file format (`## <id>: <title>`, optional `deps:`,
`Goal:`, criteria).

Scope (D10, D21, D22): two small demo projects that are alike in what they do and differ in what
matters to TFP: the deploy target and the forge. Each has DEV/QA/PROD, runs **locally only** for now
(the cloud part waits for Q23) and has the signals later phases need. Phase 0b is about bringing the
environments up. Gates, evidence and promotion are phase 3, so for now a version is deployed to an
environment by a plain script.

Where the work happens (D22, D27). Each demo project is its own repo that uses TFP. The test bed's
spec, harness and checklist are TFP's test equipment and live in the TFP repo under `testbed/`. So:
- `tb-*` tasks below the line "TFP repo" go on TFP's own board (`tasks/` on main) and change only
  `testbed/`, never the toolset.
- `tba-*` tasks go on the board of demo repo (a) and `tbb-*` on demo repo (b), once those exist.
- **Human prerequisite** (agents can't do it): the two repos, created empty on 2026-12-07:
  (a) `tfp-testbed-k8s`, https://gitlab.com/sonensei-group/tfp-testbed-k8s, and
  (b) `tfp-testbed-compose`, https://github.com/OldPeasant/tfp-testbed-compose. Names: `tfp-testbed`
  plus the deploy target, without forge or language (D2: projects may move between forges).
  Agent access (2026-12-07): a deploy key with write access per repo (SSH; free on both forges,
  works for that one repo only, can't change settings). Pushes to `main` are allowed for the key
  until the merge bot (D11, phase 2). Agent machines reach (a) through the SSH alias
  `gitlab-tfp-testbed` (`gitlab-tfp-testbed:sonensei-group/tfp-testbed-k8s.git`).

Decided (D28, 2026-12-07):
1. **The demo app is a small "short links" service:** create a link, resolve it with a redirect,
  list links, count hits. It has a database, an HTTP API, a read/write mix and a natural hot path
  (resolve), so metrics, slow queries and regressions mean something. Small enough to stay
  uninteresting.
2. **(a) and (b) are the same app, implemented twice, in different stacks.** (a) is Python
  (FastAPI) + Postgres on k3d with Helm. (b) is TypeScript (Node) with Postgres in docker
  compose, plus a static frontend. Two languages keep the "different projects" claim honest
  (dependency scanners, build tools, test runners all differ) at little extra cost.
3. **(b) uses docker compose, not serverless.** Serverless needs a cloud account (Q23). We can add a
  serverless variant later.
4. **Fault injection is built in** (error rate, extra latency, a slow query), switched on per
  environment by a setting. Without it, phase 5's rollback and ops loop have nothing to find.

---
TFP repo

## tb-spec: Test bed specification
Goal: One shared spec both demo projects implement, so they behave the same and differ only where
intended.
- [ ] `testbed/SPEC.md`: API (create, resolve, list, stats), data model, the synthetic baseline
      dataset (D23: DEV is reset to it), fault injection switches and their effect, the signals every
      project must emit (OTel traces, Prometheus metrics with fixed names, JSON logs to Loki).
- [ ] `testbed/environments.md`: DEV/QA/PROD per project, how to reach each locally (ports or
      hostnames), what "deploy version X to env E" means for k3d and for compose.
- [ ] The project setup files each demo repo starts from: SPEC.md, AGENTS.md, `.taskcheck`, and a
      first board draft for `tba-*` / `tbb-*`.

## tb-repos: Create and seed the two demo repos
deps: tb-spec
Goal: Both demo repos exist, are set up as TFP projects and have their first boards.
- [ ] Human prerequisite done (repos, agent tokens); otherwise hold with that note.
- [ ] Each repo is seeded with the setup files from `tb-spec`, its board (`tba-*` or `tbb-*`) and a
      passing `.taskcheck` on the empty skeleton.
- [ ] `testbed/README.md` in TFP links both repos and says how to run agents on them.

## tb-harness: Local test bed harness
deps: tb-spec
Goal: One command brings everything up or down on a developer machine, so every later phase can be
verified the same way.
- [ ] `testbed/up`, `down`, `status`: start or stop k3d (a) and compose (b), each with DEV/QA/PROD
      and a shared observability stack (OTel collector, Prometheus, Loki, Grafana).
- [ ] `testbed/deploy <project> <env> <version>` and `testbed/reset-dev <project>` (back to the
      latest main build plus the synthetic baseline).
- [ ] `testbed/load <project> <env>`: steady synthetic traffic, so metrics aren't empty.
- [ ] `down` leaves no containers, clusters or volumes behind. The documentation says what is
      needed (Docker, k3d, Helm) and how much RAM.

## tb-verify: Phase verification checklist
deps: tb-harness, tb-repos
Goal: A written, repeatable check that a phase works on both projects (D10). Phase 0b is its first
user.
- [ ] `testbed/VERIFY.md` has a section per phase with the steps and the expected result. Phase 0b:
      bring up both, deploy one version per environment, load traffic, see traces, metrics and logs
      of every environment in Grafana, switch on a fault on QA and see it in the metrics.
- [ ] Phase 0b checklist run on both projects, results recorded as evidence.

---
Demo repo (a): GitLab, k3d, Python + Postgres

## tba-app: Short-links service
Goal: The service as specified in `testbed/SPEC.md`, with tests.
- [ ] API, Postgres migrations, synthetic baseline seed, fault injection switches.
- [ ] OTel traces, Prometheus metrics, JSON logs as specified.
- [ ] Unit and API tests in `.taskcheck`.

## tba-deploy: Container image, Helm chart, three environments on k3d
deps: tba-app
- [ ] The image is built from the repo. A Helm chart is deployed per environment (namespaces dev,
      qa, prod), each with its own Postgres.
- [ ] `testbed/deploy a <env> <version>` works against it.

## tba-ci: GitLab CI pipeline (thin)
deps: tba-app
- [ ] Pipeline: test, build image, push to the registry, dependency scan (D26, scanner chosen in
      `p1-dep-scan`). It calls repo scripts only, no logic in the YAML (07: thin wrappers).

---
Demo repo (b): GitHub, docker compose, TypeScript

## tbb-app: Short-links service and static frontend
Goal: The same spec, different stack.
- [ ] API, database, synthetic baseline, fault injection, signals as specified.
- [ ] A static frontend (list, create, stats) served separately from the API.
- [ ] Tests in `.taskcheck`.

## tbb-deploy: Compose files for three environments
deps: tbb-app
- [ ] DEV/QA/PROD as separate compose projects on one host, isolated (own network, volume, ports).
- [ ] `testbed/deploy b <env> <version>` works against it.

## tbb-ci: GitHub Actions workflow (thin)
deps: tbb-app
- [ ] Workflow: test, build, push image, dependency scan. Calls repo scripts only.
