# Test bed harness

One command brings the local test bed up or down, so every phase is verified the same way (D22,
D23, D28). It implements [../environments.md](../environments.md); the app it runs is specified in
[../SPEC.md](../SPEC.md). Local only for now (Q23).

```sh
testbed/up                 # shared stack + k3d (a) + compose (b), latest main deployed to every env
testbed/up b               # only the compose side (no k3d needed); `up a` only the k3d side
testbed/up --no-deploy     # infrastructure only
testbed/status             # what runs where: asks every environment's /version and /readyz
testbed/deploy a qa 3f9c2a1b7d4e
FAULT_ERROR_RATE=0.2 testbed/deploy a qa 3f9c2a1b7d4e   # same version, fault on for this deploy
testbed/reset-dev b        # DEV: latest main build + `seed --reset` (the synthetic baseline)
testbed/load b qa          # steady traffic until Ctrl-C (--rps 5, --duration S, --workers 4)
testbed/down               # removes everything, then checks nothing is left
```

`testbed/<command>` are thin wrappers around `testbed/bin/testbed <command>` (Python 3, standard
library only). Every command exits non-zero on failure.

## What you need

| | Needed for | Version |
|---|---|---|
| Docker Engine with the compose plugin, or Docker Desktop | everything | Engine 27+, Compose v2 |
| k3d, kubectl, Helm | project (a) only | k3d 5.x, Helm 3 |
| git, Python 3 | everything | Python 3.9+ |
| network access | first run: images from Docker Hub, the demo repos from GitLab/GitHub | |

Podman with `podman-compose` works for the shared stack and project (b) (that is how the harness was
tested); k3d on rootless Podman is not supported by k3d itself, use Docker for (a).

**Linux is the tested platform.** Prometheus, Grafana and the log agent of the shared stack use
host networking (`network_mode: host`), which works as expected only on Linux. Docker Desktop
(macOS) needs its host-networking feature enabled for them to be reachable on `localhost`; that
setup is untested.

**Resources** (measured 2026-12-07 on Fedora/Podman): the shared stack (collector, Tempo, Loki,
Prometheus, Grafana, log agent, registry) uses about **300 MB RAM** idle and **1.7 GB** of images.
k3d (one k3s node) adds about 600 MB, and each environment (app + Postgres) about 100-150 MB, so
**about 2.5 GB RAM with all six environments up**; plan for 4 GB free and 10 GB disk (images,
the registry, six Postgres volumes). These are estimates until the demo apps exist (`tba-app`,
`tbb-app`); `tb-verify` records the real numbers.

Ports (all on 127.0.0.1): 3000 Grafana, 9090 Prometheus, 3100 Loki, 3200 Tempo, 4317/4318 OTLP,
5001 registry, 6550 Kubernetes API of the k3d cluster, 8081-8083 / 8181-8183 / 8191-8193 the apps,
5471-5473 / 5481-5483 Postgres.

## What each command does

**up [a] [b] [--no-deploy]**
1. Creates the Docker network `tfp-testbed-obs` and starts the shared stack, compose project
   `tfp-testbed-obs` ([../observability/compose.yaml](../observability/compose.yaml)), and waits until
   Grafana, Prometheus, Loki, Tempo, the collector and the registry answer.
2. (a) Creates the k3d cluster `tfp-testbed-a` (one server, no agents, Traefik off) on that network,
   with the port mappings of environments.md section 2 and the registry mirrors of
   [../observability/k3d-registries.yaml](../observability/k3d-registries.yaml); creates the namespaces
   `dev`, `qa`, `prod` and the in-cluster log agent
   ([../observability/k8s/log-agent.yaml](../observability/k8s/log-agent.yaml)). The kubeconfig context
   `k3d-tfp-testbed-a` is added but not switched to.
3. Deploys the latest main build of each project to DEV, QA and PROD (`deploy`, below). A demo repo
   without a main branch or deploy files yet is reported and skipped; `up` then exits 1 after
   bringing up everything else.

Running `up` again is safe: it starts what is missing and redeploys main.

**deploy &lt;project&gt; &lt;env&gt; &lt;version&gt;** (environments.md section 5). A version is the first 12
hex characters of a demo repo commit.
1. Fetches the demo repo into a bare mirror and extracts the commit with `git archive` (a clean
   checkout, never a working tree), cached in `~/.cache/tfp-testbed/checkouts/`.
2. Builds and pushes the image(s) unless `localhost:5001` already has the tag
   (`docker build -f Dockerfile .` in (a); `api/Dockerfile` with context `api/` and `web/Dockerfile`
   with context `web/` in (b)).
3. (a) `helm upgrade --install shortlinks deploy/helm/shortlinks -n <env> -f deploy/helm/values-<env>.yaml --set image.tag=<version> --set-string env.APP_VERSION=… env.APP_COMMIT=… [env.FAULT_*=…] --wait --timeout 2m`;
   (b) `APP_VERSION=… APP_COMMIT=… [FAULT_*=…] docker compose -p tfp-testbed-b-<env> -f deploy/compose.yaml --env-file deploy/<env>.env up -d --wait`.
   Under Podman (and with a compose without `up --wait`) it runs `up -d` without `--wait`:
   podman-compose's `--wait` never returns once the one-shot `migrate`/`seed` services have exited,
   and step 4 checks readiness itself anyway.
4. Waits (at most 2 minutes) until `/readyz` is 200 and `/version` reports the version and env, and
   prints the result.

`FAULT_*` variables in the harness's own environment override the env's settings file for that
deploy (environments.md section 6); a deploy without them switches the faults off again.

**reset-dev &lt;project&gt;** (environments.md section 7): deploys the latest main build to DEV (faults
off), runs `seed --reset` with that image (a: a Job in namespace `dev` with the settings of the
running Deployment; b: `docker compose -p tfp-testbed-b-dev run --rm --no-deps api seed --reset`), then
checks the baseline through the API (`/api/stats`: 50 links, 12750 hits, top `seed-050`...`seed-046`).

**load &lt;project&gt; &lt;env&gt;**: steady synthetic traffic at `--rps` requests per second (default 5)
until Ctrl-C or `--duration` seconds. Mix: 70% resolve of a baseline slug (`/r/seed-001`...`050`),
5% resolve of an unknown slug (404), 8% list, 5% one link, 5% link stats, 4% global stats, 3% create
(without slug). Redirects are not followed. Prints counts by status every 10 s; exits 1 if no
request was sent.

**status**: the shared stack's health, whether the cluster runs, and for each of the six environments
the version and readiness it reports (and (b)'s frontend). The harness keeps no record of its own.
Informational only: it changes nothing and always exits 0, also when something is down.

**down**: deletes the k3d cluster, the compose projects `tfp-testbed-b-dev|qa|prod` and
`tfp-testbed-obs` with their volumes (removed by compose label, so no compose file is needed), the
registry and the network, then lists anything named `tfp-testbed` that is still there and exits 1 if
there is. Images stay in the local image cache (`docker image prune` removes them); the demo repo
mirrors and checkouts stay in `~/.cache/tfp-testbed` (delete the folder to remove them).

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `TESTBED_REPO_A` | `https://gitlab.com/sonensei-group/tfp-testbed-k8s.git` | demo repo (a): URL or path; agents use `gitlab-tfp-testbed:sonensei-group/tfp-testbed-k8s.git` |
| `TESTBED_REPO_B` | `https://github.com/OldPeasant/tfp-testbed-compose.git` | demo repo (b) |
| `TESTBED_CACHE` | `~/.cache/tfp-testbed` | repo mirrors and checkouts |
| `TESTBED_DOCKER` | `docker` | Docker CLI |
| `TESTBED_DOCKER_SOCK` | `/var/run/docker.sock`; Podman: `$XDG_RUNTIME_DIR/podman/podman.sock` | socket the log agent reads container logs from |

## How the signals flow

- **Traces:** apps export OTLP/HTTP to the collector (`http://otel-collector:4318` from (b)'s `api`
  on the `tfp-testbed-obs` network, `http://host.k3d.internal:4318` from k3d pods), which forwards
  them to Tempo.
- **Metrics:** Prometheus runs on the host network and scrapes the six APIs at their host addresses
  (`127.0.0.1:8081`...), adding the target labels `project` and `env`
  ([../observability/prometheus.yml](../observability/prometheus.yml)). An environment that is not up
  is a target with `up == 0`.
- **Logs:** the shared stack's log agent (Grafana Alloy) reads the stdout of the (b) containers
  through the Docker socket; the in-cluster agent reads the pods of `dev`, `qa`, `prod` through the
  Kubernetes API and pushes to Loki at `host.k3d.internal:3100`. Loki labels: `project`, `env`,
  `service` (from the JSON line, else the compose service or container name), `level` (from the JSON
  line); Loki 3 adds `service_name` by itself.
- **Grafana** (http://localhost:3000, anonymous admin) has Prometheus, Loki and Tempo provisioned,
  with links from a log line's `trace_id` to the trace and from a span to its logs.

Why Prometheus and Grafana use the host network: the apps publish their ports on 127.0.0.1 only, which
a container on a bridge network can't reach through `host.docker.internal` on Linux. k3d pods reach
the collector and Loki through `host.k3d.internal`, the gateway address of `tfp-testbed-obs`, where
[../observability/compose.k3d.yaml](../observability/compose.k3d.yaml) publishes those two ports
(only when (a) is started).

## Tests

`python3 tests/e2e_testbed.py` runs the whole cycle for project (b) against the local Docker or
Podman with a small fixture demo repo (fake API with the same interface): `up b --no-deploy`,
`deploy` (build from a clean commit, push, FAULT pass-through), `status`, `load`, `reset-dev`, the
Prometheus labels, the Loki labels and `down` leaving nothing behind. It takes a few minutes and needs
the ports above free, so it is not part of `.taskcheck`. `python3 tests/test_testbed_harness.py` has
the fast unit tests (no Docker needed).
