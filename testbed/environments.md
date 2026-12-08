# Test bed: environments

Each demo project has three environments, DEV, QA and PROD, all on one developer machine for now
(D22; the cloud part waits for Q23). The app they run is specified in [SPEC.md](SPEC.md). The
harness (`tb-harness`, `testbed/bin/`) implements what this file describes; the demo repos
(`tba-deploy`, `tbb-deploy`) provide the chart and compose files it drives.

## 1. What runs

```
                         shared, compose project "tfp-testbed-obs"
              +---------------------------------------------------------------+
              | OTel collector | Prometheus | Loki | Grafana | image registry |
              +---------------------------------------------------------------+
                   ^ traces, logs          ^ scrape /metrics          | images
   (a) k3d cluster "tfp-testbed-a"                (b) docker compose
   namespaces dev | qa | prod                     projects tfp-testbed-b-dev | -qa | -prod
   each: shortlinks + migrate job + Postgres      each: api + web + migrate + Postgres
```

- Six environments, each with **its own Postgres** (own volume), no data shared between them.
- One observability stack and one image registry for both projects. They run in docker compose
  (project `tfp-testbed-obs`), so they keep running while a cluster is recreated.
- Names are fixed: `env` is `dev`, `qa`, `prod`; `project` is `a`, `b`. They are the `APP_ENV` and
  `TESTBED_PROJECT` settings and the Prometheus/Loki labels (SPEC.md, section 6).

## 2. How to reach each environment

Everything binds to `127.0.0.1` only.

| | DEV | QA | PROD |
|---|---|---|---|
| (a) API | http://localhost:8081 | http://localhost:8082 | http://localhost:8083 |
| (a) Postgres | localhost:5471 | localhost:5472 | localhost:5473 |
| (b) API | http://localhost:8181 | http://localhost:8182 | http://localhost:8183 |
| (b) frontend | http://localhost:8191 | http://localhost:8192 | http://localhost:8193 |
| (b) Postgres | localhost:5481 | localhost:5482 | localhost:5483 |

The scheme: `8<project><env>` with project a=0, b=1 (and 9 for b's frontend), env dev=1, qa=2,
prod=3; Postgres `54<7|8><env>`. Database user, password and name are `shortlinks` in every
environment (local test bed, nothing secret; the cloud variant will use real secrets).

| Shared | Address |
|---|---|
| Grafana | http://localhost:3000 (anonymous admin, local only) |
| Prometheus | http://localhost:9090 |
| Loki | http://localhost:3100 |
| OTel collector | localhost:4317 (OTLP/gRPC), localhost:4318 (OTLP/HTTP) |
| Image registry | localhost:5001 |

`BASE_URL` of each API is its address in the table (e.g. `http://localhost:8081`), so `short_url`s
work from the host. (b)'s `CORS_ORIGINS` is its frontend address, `API_BASE_URL` its API address.

### (a) k3d
- Cluster `tfp-testbed-a`, one server node, no agents. The three API ports and three Postgres
  ports are k3d port mappings to NodePorts (`8081 -> 30081`, `5471 -> 30471`, and so on), so no
  ingress or hostnames are needed and `kubectl port-forward` isn't either.
- Namespaces `dev`, `qa`, `prod`; one Helm release `shortlinks` per namespace, one replica (so a
  scrape of the NodePort sees the only pod).
- Images are pulled from the shared registry (k3d registry `k3d-tfp-testbed-registry`, inside the
  cluster `k3d-tfp-testbed-registry:5000`, from the host `localhost:5001`).
- Pods reach the shared stack at `host.k3d.internal` (OTLP `http://host.k3d.internal:4318`). Pod logs
  go to Loki through a log agent in the cluster (part of `tb-harness`).

### (b) docker compose
- Three compose projects `tfp-testbed-b-dev`, `-qa`, `-prod` from the same compose file with a
  per-environment env file, each with its own network and volume, so they are isolated from each
  other and can be brought up and down separately.
- The `api` service joins the external network `tfp-testbed-obs` as well, so it reaches
  `http://otel-collector:4318`. Container stdout goes to Loki through the log agent of the shared
  stack (it picks containers by the compose project label). A service that lists `default` next
  to `tfp-testbed-obs` must also declare `default: {}` under the top-level `networks:`:
  podman-compose otherwise fails with "missing networks: default" (Docker Compose accepts both).

### Prometheus targets
Prometheus scrapes every API at its host address above (`127.0.0.1:<port>/metrics`; Prometheus
runs on the host network, because a port published on 127.0.0.1 isn't reachable through
`host.docker.internal` on Linux) and adds the target labels `project` and `env`. This works the same
for k3d and compose and needs no service discovery.

## 3. Versions and images

- A **version** is the first 12 hex characters of the commit the image was built from, e.g.
  `3f9c2a1b7d4e`. It is the image tag and `APP_VERSION`; `APP_COMMIT` is the full sha. Branch names
  are not versions.
- Images: `localhost:5001/tfp-testbed-a/shortlinks:<version>`;
  `localhost:5001/tfp-testbed-b/api:<version>` and `localhost:5001/tfp-testbed-b/web:<version>`.
- **Build once** (04-delivery.md): one image per version, the same image for DEV, QA and PROD;
  everything that differs per environment is a setting.
- Until the CI tasks (`tba-ci`, `tbb-ci`) push to the forge registries, the harness builds the
  image itself when a version isn't in the registry yet: from a clean checkout of that commit in the
  demo repo (never from a dirty working tree), with the repo's own build (`docker build`), then
  pushes it to `localhost:5001`.
- **Latest main build** = the version of the demo repo's `origin/main` head.

## 4. Settings per environment

Each demo repo keeps one committed settings file per environment, with every non-default setting
of SPEC.md section 6 (`APP_ENV`, `BASE_URL`, `CORS_ORIGINS`, `LOG_LEVEL`, `FAULT_*`):
- (a): `deploy/helm/values-<env>.yaml` (the chart turns them into environment variables);
- (b): `deploy/<env>.env` (compose `--env-file`).

`APP_VERSION` and `APP_COMMIT` are not in these files: the deploy sets them. All faults are off in
the committed files.

## 5. What "deploy version X to env E" means

`testbed/deploy <project> <env> <version>`. It is done when the environment serves X, and fails
otherwise. In both targets:
1. Make sure image X exists in the registry (section 3).
2. Run the migrations of X against E's database, as a separate one-shot step, and wait for it.
   Migrations are expand-only (SPEC.md, section 3), so the running old version keeps working.
3. Start X with E's settings and replace the old version.
4. Run `seed --if-empty` (SPEC.md, section 4).
5. Wait until `GET /readyz` is `200` and `GET /version` reports `version = X` and `env = E`, at
   most 2 minutes. Print the result.

**(a) k3d:** steps 2-3 are one
`helm upgrade --install shortlinks deploy/helm/shortlinks -n <env> --create-namespace -f deploy/helm/values-<env>.yaml --set image.tag=<X> --wait --timeout 2m`.
The chart runs the migrations as a `pre-install,pre-upgrade` hook Job with image X, then rolls the
Deployment. Step 4 is a `post-install,post-upgrade` hook Job (`seed --if-empty`). Postgres is part
of the chart (one StatefulSet with a PersistentVolumeClaim per namespace), not upgraded by a deploy.

**(b) compose:**
`APP_VERSION=<X> APP_COMMIT=<sha> docker compose -p tfp-testbed-b-<env> -f deploy/compose.yaml --env-file deploy/<env>.env up -d --wait`.
The compose file has `db`, `migrate` (one-shot, image X, depends on `db` healthy), `seed`
(one-shot, `seed --if-empty`, depends on `migrate` completed), `api` (depends on `seed`
completed) and `web`. Compose recreates `api` and `web` only when the version or settings changed.

What the harness passes, so the chart and the compose file must accept it:
- (a): `image.tag`, and the map `env` of extra environment variables of the app containers, merged
  over the values file (`--set-string env.APP_VERSION=<X> --set-string env.APP_COMMIT=<sha>`, plus
  `env.FAULT_*` for a fault experiment, section 6). The image repository is the chart's default,
  `localhost:5001/tfp-testbed-a/shortlinks` (the k3d nodes mirror it to the registry).
- (b): `APP_VERSION`, `APP_COMMIT` and any `FAULT_*` as shell variables. Compose gives shell
  variables precedence over `--env-file` only for `${...}` interpolation, so `compose.yaml` takes
  every `FAULT_*` setting by interpolation (`FAULT_ERROR_RATE: ${FAULT_ERROR_RATE:-0}`), not with
  `env_file:`.

The harness does not keep its own record of what runs where: `testbed/status` asks each
environment's `/version`. (Desired versions in `environments/<env>.yaml` and promotion gates come
in phase 3, 04-delivery.md.) Rollback, for now, is deploying the previous version.

## 6. Switching faults

Faults are settings (SPEC.md, section 5), so switching one is a redeploy of the **same version**
with other settings:
- for a lasting change, edit `FAULT_*` in E's settings file and deploy;
- for an experiment (the phase checklists), `testbed/deploy` passes `FAULT_*` variables from its
  own environment through and they override the file for that deploy:
  `FAULT_ERROR_RATE=0.2 testbed/deploy a qa <current version>`. Deploying again without them
  switches the fault off.

## 7. Resetting DEV

`testbed/reset-dev <project>` (D23: what happens when a DEV lease is released):
1. deploy the latest main build to DEV (section 5);
2. run `seed --reset` in DEV with that version's image (a: a Job in namespace `dev`;
   b: `docker compose -p tfp-testbed-b-dev run --rm api seed --reset`).

Afterwards DEV runs main and its database holds exactly the baseline (SPEC.md, section 4). QA and
PROD are never reset; `seed --reset` refuses there.

## 8. What a machine needs

Linux (the tested platform), Docker Engine 27+, k3d 5.x, kubectl, Helm 3, curl, Python 3. The
shared stack uses Linux host networking (Prometheus, Grafana and the log agent run with
`network_mode: host`); Docker Desktop on macOS needs its host-networking feature enabled and is
untested.
About 4 GB free RAM with everything up (six small apps and Postgres instances, k3d, the
observability stack) and 10 GB disk; the measured numbers and how to use the harness are in
[bin/README.md](bin/README.md). `testbed/down` removes all of it: the cluster, the compose projects,
their volumes and the registry.
