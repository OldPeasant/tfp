# Test bed: phase verification checklist

A phase of TFP counts as working only when it works on **both** demo projects, (a) k3d and (b)
compose (D10, D27). This file is the check, one section per phase: the steps, run in order, and what
each step must show. Phase 0b is its first user; the sections of later phases get their steps when
the phase is planned (its board), and the phase's last task runs them.

How to use it:
- Run every step for (a) and for (b). A step passes only when you saw its expected result on both;
  "should work" is not a result.
- Record a run under "Runs" at the end of the phase's section: date, machine (OS, Docker or Podman
  version, k3d/Helm versions), the demo repo commits, and per step pass/fail with what you saw (the
  number, the query result). The task that runs the checklist records the same as its evidence
  (`python tasks.py verify`).
- Commands are run from the TFP repo root. Each signal check has a Grafana step (what a human looks
  at) and an HTTP query that shows the same thing, so a run can be repeated without a browser.
- Addresses and names are those of [environments.md](environments.md); the harness is described
  in [bin/README.md](bin/README.md), the signals in [SPEC.md](SPEC.md) section 6.

## Phase 0b: test bed

What it proves: both projects run DEV, QA and PROD locally, a given version can be deployed to each
environment, and every environment's traces, metrics and logs arrive in the one shared Grafana,
including a fault switched on in one environment.

Needs: the machine of [bin/README.md](bin/README.md) "What you need" (Docker Engine, k3d, kubectl,
Helm for (a)); ports free; both demo repos with the app and the deploy files on `main` (tasks
`tba-app`, `tba-deploy`, `tbb-app`, `tbb-deploy` done).

Set once per run (shell variables used below):
```sh
VA=$(git ls-remote https://gitlab.com/sonensei-group/tfp-testbed-k8s.git refs/heads/main | cut -c1-12)
VB=$(git ls-remote https://github.com/OldPeasant/tfp-testbed-compose.git refs/heads/main | cut -c1-12)
```
(Agents use the SSH URLs of [README.md](README.md), or `TESTBED_REPO_A`/`TESTBED_REPO_B`.)

### 1. Bring up both
```sh
testbed/up
testbed/status
```
Expected: `up` exits 0. `status` shows the shared stack (Grafana, Prometheus, Loki, Tempo, OTel
collector, registry) up, the cluster `tfp-testbed-a` running, and all six environments ready
(a: `dev`, `qa`, `prod` on 8081-8083; b: 8181-8183 plus the frontends on 8191-8193), each reporting
the latest main build (`$VA` / `$VB`) and its own env.

### 2. Deploy one version per environment
`up` already deployed main everywhere; this step deploys explicitly, with a version given:
```sh
for e in dev qa prod; do testbed/deploy a $e $VA && testbed/deploy b $e $VB || echo "FAIL $e"; done
testbed/status
curl -s localhost:8082/version; curl -s localhost:8182/version
```
Expected: every `deploy` exits 0 and prints that the env serves the version. `/version` of each
environment reports `version` = `$VA` resp. `$VB` and `env` = its env (`dev`/`qa`/`prod`). A second
deploy of the same version is a no-op apart from the hook jobs (no image rebuild: the registry
already has the tag). Also check isolation: a link created in one env isn't in another:
```sh
curl -s -XPOST localhost:8081/api/links -H 'content-type: application/json' -d '{"url":"https://example.com/x","slug":"verify-iso"}'
curl -s -o /dev/null -w '%{http_code}\n' localhost:8082/api/links/verify-iso   # 404
```
(same for (b) on 8181/8182).

### 3. Load traffic
Load all six environments at once for 5 minutes (one `load` per environment):
```sh
for p in a b; do for e in dev qa prod; do testbed/load $p $e --duration 300 > /tmp/load-$p-$e.log 2>&1 & done; done; wait
tail -n 3 /tmp/load-*.log
```
Expected: each `load` exits 0 and its counts show mostly `302`/`200`/`201` and some `404`
(the unknown-slug share), **no `500`** (faults are off) and no connection errors. Steps 4-6 can run
while the load is going; step 7 needs the load as well (start it again).

### 4. Metrics of every environment
Grafana: http://localhost:3000 -> Explore -> Prometheus:
`sum by (project, env) (rate(http_server_requests_total[1m]))`.
```sh
curl -sG localhost:9090/api/v1/query --data-urlencode 'query=sum by (project, env) (rate(http_server_requests_total[1m]))'
curl -sG localhost:9090/api/v1/query --data-urlencode 'query=up{job="shortlinks"}'
curl -sG localhost:9090/api/v1/query --data-urlencode 'query=count by (project, env, version) (shortlinks_build_info)'
```
Expected: six series (project `a`/`b` x env `dev`/`qa`/`prod`), each with a rate > 0 (about the
`--rps` of the load); `up` = 1 for the six app targets; `shortlinks_build_info` shows `$VA` for
project a and `$VB` for project b. The metric names and labels are exactly those of SPEC.md section 6
(spot-check `shortlinks_redirects_total`, `shortlinks_db_query_duration_seconds_bucket`).

### 5. Logs of every environment
Grafana: Explore -> Loki: `sum by (project, env) (count_over_time({service="shortlinks"}[5m]))`.
```sh
curl -sG localhost:3100/loki/api/v1/query --data-urlencode 'query=sum by (project, env) (count_over_time({service="shortlinks"}[5m]))'
curl -sG localhost:3100/loki/api/v1/query_range --data-urlencode 'query={project="a", env="qa"} | json | msg="request"' --data-urlencode limit=1
```
Expected: six series, each > 0. A request line is JSON with `ts`, `level`, `msg: "request"`,
`service`, `version`, `env`, `project`, `trace_id`, `span_id`, `method`, `route`, `status`,
`duration_ms`, and its labels are `project`, `env`, `service`, `level`.

### 6. Traces of every environment
Grafana: Explore -> Tempo -> TraceQL:
`{resource.service.name="shortlinks" && resource.deployment.environment.name="qa"}`; open one trace
of `GET /r/{slug}`. From a log line of step 5, the `trace_id` link opens the same trace.
```sh
for p in a b; do for e in dev qa prod; do
  printf '%s/%s: ' $p $e
  curl -sG localhost:3200/api/search --data-urlencode "q={resource.service.namespace=\"testbed-$p\" && resource.deployment.environment.name=\"$e\"}" --data-urlencode limit=5 \
    | python3 -c 'import json,sys; print(len(json.load(sys.stdin).get("traces", [])), "traces")'
done; done
```
Expected: every one of the six prints at least 1 trace. A resolve trace has the server span
`GET /r/{slug}`, the internal span `link.resolve` and database client spans
(`db.system.name=postgresql`); its resource has `service.version` = the deployed version.

### 7. A fault on QA shows in the metrics
With load running on both QA environments (`testbed/load a qa --duration 300 &`, same for b):
```sh
FAULT_ERROR_RATE=0.2 testbed/deploy a qa $VA
FAULT_ERROR_RATE=0.2 testbed/deploy b qa $VB
# wait 2 minutes, then:
curl -sG localhost:9090/api/v1/query --data-urlencode 'query=sum by (project, env) (rate(http_server_requests_total{status="500"}[1m])) / sum by (project, env) (rate(http_server_requests_total[1m]))'
curl -sG localhost:9090/api/v1/query --data-urlencode 'query=shortlinks_faults_active{fault="error_rate"}'
curl -sG localhost:9090/api/v1/query --data-urlencode 'query=sum by (project, env) (increase(shortlinks_faults_injected_total{fault="error"}[2m]))'
```
Grafana: the same error-rate query as a graph over the last 15 minutes.
Expected: the error ratio is about 0.2 (0.1-0.3, it is random) for `qa` of both projects and 0
(or no series) for `dev` and `prod`; `shortlinks_faults_active{fault="error_rate"}` is 0.2 for the
two QA targets and 0 for the other four; `shortlinks_faults_injected_total` grows only on QA. The
load logs show `500`s for QA only; Loki has `level="error"` request lines with `fault` for QA.

Then switch it off again and see it go away:
```sh
testbed/deploy a qa $VA && testbed/deploy b qa $VB
```
Expected: after 1-2 minutes the error ratio of QA is back to 0 and `faults_active` is 0.

### 8. Down
```sh
testbed/down
```
Expected: exits 0 and reports nothing named `tfp-testbed` left (no cluster, containers, volumes,
networks). Note the RAM used with everything up (step 3, `docker stats --no-stream` plus the k3d
node) for [bin/README.md](bin/README.md) "Resources".

### Runs

None complete yet. 2026-12-08 (task `tb-verify`, dell26/agent-2): not runnable. Both demo repos
held only their setup files on `main` (a `1f665f2`, b `09e0da4`; `tba-app`/`tbb-app` and the deploy
tasks not started), and the machine had Podman only, no Docker Engine, k3d, kubectl or Helm.

## Phase 1: continuous board

Steps written when phase 1 is planned. Must show, on both demo repos: work items of each `kind`
flow through inbox, triage and the board to done and the archive, and a dependency scanner finding
(D26) arrives in the inbox.

## Phase 2: sandbox and runtime

Steps written when phase 2 is planned. Must show, for agents working on both demo repos: no secrets
and no route to PROD from an agent container (a try fails), only allow-listed egress, and `done`
going through a change request and the merge bot on GitLab (a) and GitHub (b).

## Phase 3: environments and promotion

Steps written when phase 3 is planned. Must show, on both: what runs where is in
`environments/*.yaml`, a version is promoted DEV -> QA -> PROD only through its gates with evidence,
and a promotion without the gate's evidence or approval is refused.

## Phase 4: control plane reads

Steps written when phase 4 is planned. Must show, on both: an agent reads metrics, logs and the DEV
database through the MCP server within its token's policy, a read outside it is refused, redaction
applies and every read is in the audit log.

## Phase 5: ops loop and rollback

Steps written when phase 5 is planned. Must show, on both: a fault switched on (as in phase 0b step
7, also latency and slow query) becomes a finding on the board, a grave one is rolled back to the
previous version automatically within the guard rails, and the post-release comparison sees it.

## Phase 6: more autonomy

Steps written when phase 6 is planned, from the experience of phases 3-5.
