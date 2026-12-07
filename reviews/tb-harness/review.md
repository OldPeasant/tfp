# Code Review

Date: 2026-12-07

Task: tb-harness - Local test bed harness (up/down/deploy/reset/load)

Scope: `git diff df42293..2e9d8ab` (task commits 6d637eb, 2e9d8ab). Out of scope: tests/test_testbed_harness.py (being added concurrently by the test-writer).

Requirements:
- tasks/tb-harness.md acceptance criteria and notes
- testbed/environments.md (sections 1-8), testbed/SPEC.md (sections 4-6)
- testbed/project/{a,b}/SPEC.md, testbed/project/a/tasks/tba-deploy.md, testbed/project/b/tasks/tbb-deploy.md
- recorded assumptions (`python tasks.py assumptions`, tb-harness #1-#7)
- AGENTS.md (evidence rules)

Git range:
- Branch: main
- HEAD: 2e9d8ab03ea1f21a07977b1ed1ae3be7cf44409e
- Base/start: df42293d91a315e2f2395078bc81687e2c8fe6e6
- Commits reviewed: 2

Summary: 0 P0, 0 P1, 4 P2, 4 P3

## P0 Critical

None.

## P1 High

None.

## P2 Medium

- [ ] **CR-1 | `testbed up b` after `testbed up a` removes the OTLP/Loki ports the k3d pods use**
    - File: `testbed/bin/testbed:722` (with `obs_compose`, `testbed/bin/testbed:255-259`)
    - Category: Correctness
    - Problem: `up` adds `compose.k3d.yaml` (OTLP 4317/4318 and Loki 3100 published on the gateway of `tfp-testbed-obs`, i.e. `host.k3d.internal`) only when `a` is among the projects of *this* call: `obs_up(with_k3d="a" in projects)`. Running `testbed up b` while the cluster from an earlier `testbed up a` still exists runs `compose -f compose.yaml up -d` without the override. The `otel-collector` and `loki` services now have a different port configuration, so Docker Compose recreates them without the gateway ports. From then on the in-cluster log agent (`LOKI_URL=http://host.k3d.internal:3100/...`) and the (a) apps' OTLP exporter can no longer connect. Nothing reports an error. The README says "Running `up` again is safe" and documents `testbed/up b` as a normal command.
    - Why it matters: logs and traces of all three (a) environments stop silently after an ordinary command sequence. Later phases (tb-verify, the fault checklists) depend on those signals.
    - Suggested fix: include the k3d override whenever the cluster exists, e.g. `with_k3d = "a" in projects or cluster_exists()`, and add a unit test for that choice.

- [ ] **CR-2 | The k3d Kubernetes API server is published on 0.0.0.0**
    - File: `testbed/bin/testbed:333-338`
    - Category: Security
    - Problem: `k3d cluster create` is called without `--api-port`. k3d 5.x then publishes the API server on a random port with host IP `0.0.0.0` (the default API host; the kubeconfig k3d writes points to `https://0.0.0.0:<port>`). Every other mapping here uses `127.0.0.1` explicitly. environments.md section 2 says "Everything binds to `127.0.0.1` only".
    - Why it matters: this breaks the binding rule in the spec. A Kubernetes API is reachable from the LAN on the developer's machine. Client-cert auth protects it, but the test bed is meant to be local only (Q23).
    - Suggested fix: add `--api-port 127.0.0.1:<port>` (e.g. a fixed `127.0.0.1:6550`, or a free port picked at create time) and list it in README's port line.

- [ ] **CR-3 | macOS / Docker Desktop is documented as supported, but the stack depends on Linux host networking**
    - File: `testbed/observability/compose.yaml:79`, `:92`, `:111`; `testbed/environments.md:164`; `testbed/bin/README.md:26`
    - Category: Integration
    - Problem: Prometheus, Grafana and the log agent use `network_mode: host` and listen on `127.0.0.1` (assumption tb-harness #1, which only argues for Linux). On Docker Desktop (macOS), host networking is an opt-in feature. Without it, a host-network container lives in the VM's network namespace, so `http://localhost:3000` (Grafana) and `:9090` (Prometheus) are not reachable from the Mac. Prometheus's `127.0.0.1:808x` targets are then the VM's loopback, not the app ports published on the Mac. Still, environments.md section 8 says "Linux or macOS, Docker (Engine 27+ or Docker Desktop)" and the README lists "Docker Desktop" for "everything". The harness was only run on Linux/Podman.
    - Why it matters: the documented machine requirements (acceptance criterion 4, "The documentation says what is needed") are wrong for one of the two named platforms. A macOS developer gets an empty Grafana with no error.
    - Suggested fix: either limit the documented support to Linux (and record the macOS gap as an assumption or open item), or document the Docker Desktop host-networking requirement and record that it was not verified.

- [ ] **CR-4 | The k3d / Helm path (project a) has never been executed; criteria 1, 2 and 4 must not be claimed for (a)**
    - File: `testbed/bin/testbed:327-343`, `:471-495`, `:545-575`; `testbed/observability/k8s/log-agent.yaml`; `testbed/observability/compose.k3d.yaml`
    - Category: Tests
    - Problem: `tests/e2e_testbed.py` covers only project (b). k3d, helm and kubectl are not installed on this machine (assumption tb-harness #3 says "Untested"). So `cluster_up`, the helm deploy, `seed_reset_job`, the in-cluster Alloy manifest and the gateway port publishing for `host.k3d.internal` have not run. Criteria 1 ("start or stop k3d (a)"), 2 (deploy/reset-dev, which includes (a)) and 4 (down leaves no cluster) name the k3d side explicitly. No evidence is recorded yet (`tasks.py verify tb-harness` shows all four unticked).
    - Why it matters: AGENTS.md "Evidence" requires running what the criterion names. A (b)-only e2e run is not evidence for (a).
    - Suggested fix: for the (a) part, record the criteria with `verify --skip "<why>"` plus an `assume` entry, instead of claiming them from the (b) run. Optionally, have the unit tests assert the exact `k3d cluster create`, `helm upgrade` and seed-reset Job arguments so the untested path is at least checked for shape.

## P3 Low

- [ ] **CR-5 | Unfiltered tar extraction on Python 3.9-3.11, which the README declares supported**
    - File: `testbed/bin/testbed:398-401`
    - Category: Security
    - Problem: `checkout()` uses `filter="data"` only when `sys.version_info >= (3, 12)`. On older interpreters it calls `tar.extractall(dest)` with no filter. The README says "Python 3.9+". The archive comes from a fetched repository whose objects are not fsck-checked, so a crafted tree could write outside `dest`. The filter was also backported to 3.9.17 / 3.10.12 / 3.11.4, but the version check skips it there.
    - Why it matters: this is defence in depth against a compromised or malicious demo repo URL (`TESTBED_REPO_*` accepts any URL or path).
    - Suggested fix: use the filter when `hasattr(tarfile, "data_filter")`. Otherwise, reject members whose resolved path is outside `dest` or that are links pointing outside it.

- [ ] **CR-6 | `git archive` failure ends in a Python traceback instead of a `testbed:` error**
    - File: `testbed/bin/testbed:394-395`
    - Category: Quality
    - Problem: `checkout()` calls `subprocess.run([... "git", "archive" ...], check=True)` directly. A failure raises `CalledProcessError`, which `main()` does not catch (it catches only `Fail`). The user then sees a stack trace, while every other external command goes through `run()` and gets a clean message and exit 1.
    - Why it matters: this breaks the README promise of clean failures ("Every command exits non-zero on failure", with a message). A failed archive also leaves a partial `dest` until the next call removes it.
    - Suggested fix: check the return code and raise `Fail` (with git's stderr).

- [ ] **CR-7 | `status` docstring promises an exit code it never returns**
    - File: `testbed/bin/testbed:778`, `:802`
    - Category: Quality
    - Problem: the docstring says "0 if every environment that should run answers", but `status()` always returns 0, even when the whole shared stack is down.
    - Why it matters: a script or a later task relying on the documented exit code would get a false success.
    - Suggested fix: either return non-zero when a shared-stack component is down, or correct the docstring to say `status` is informational and always exits 0.

- [ ] **CR-8 | The e2e leftover check ignores `TESTBED_DOCKER`**
    - File: `tests/e2e_testbed.py:296`, `:298`
    - Category: Tests
    - Problem: the final assertions call `docker ps` and `docker volume ls` directly. The harness itself uses `TESTBED_DOCKER`. On a Podman machine without a `docker` alias (README: "Podman ... works"), the test either fails with `FileNotFoundError` or checks a different engine than the one the harness used.
    - Why it matters: the check behind criterion 4 for (b) ("down leaves nothing behind") only holds when `docker` is the engine the harness drove.
    - Suggested fix: use `os.environ.get("TESTBED_DOCKER", "docker")` in the test.

## Review conclusion

Material issues found; fix before completing the task.

Checked and found consistent with the spec:
- port scheme 808x/818x/819x and 547x/548x, and the NodePort mapping `-p 127.0.0.1:<host>:30<xxx>@server:0`;
- k3d 5.x flags (`--network`, `--registry-config`, `--k3s-arg --disable=traefik@server:0`, `--kubeconfig-update-default`, `--kubeconfig-switch-context=false`);
- the helm and compose commands of environments.md section 5;
- FAULT_* pass-through and reset (`deploy_env`, `reset_dev` with `faults={}`);
- the baseline check values (50 links, 12750 hits, top seed-050..046);
- `down` order (cluster delete, which also removes the kubeconfig entry; compose projects by label; registry; network; then the leftover scan, which also matches k3d's `k3d-tfp-testbed-a-*` volumes);
- the load generator's pacing and status counting;
- Prometheus/Tempo/collector/Grafana configs (0.0.0.0 OTLP receivers inside containers, `$$` escaping in the derived field, `fallback_scrape_protocol` for Prometheus 3);
- all published ports on 127.0.0.1, apart from the gateway-only k3d override and CR-2.
