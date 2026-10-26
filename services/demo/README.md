# demo

Roadmap step 5. Decisions: [003 — regions as node labels](../../docs/decisions/003-k3d-regions-as-node-labels.md),
[007 — stateless moves](../../docs/decisions/007-stateless-moves-stateful-home.md),
[008 — energy estimate](../../docs/decisions/008-energy-estimation-not-kepler.md).

A small stand-in for the future portal services (auth, people, class, UIs). It is the
**first carbon-aware workload**: the region-scheduler (step 6) moves it between `west`,
`central` and `south`. It does no real work — it only:

1. **says where it runs** (pod and node), so a move is visible in a browser or with curl;
2. **uses a steady bit of CPU**, so the energy and gCO2 estimate (step 9) has something
   to measure.

## API

| Method | Path       | What it does                                          |
| ------ | ---------- | ----------------------------------------------------- |
| `GET`  | `/`        | `{"pod": "...", "node": "...", "uptime_seconds": 42}` |
| `GET`  | `/health`  | `{"status": "ok"}` — Kubernetes probes                |
| `GET`  | `/metrics` | Prometheus metrics                                    |

The **region** is not in the answer: Kubernetes does not give a pod its node's labels.
The node name is enough (`k3d-carbon-portal-agent-2` = `south`, see
[deploy/k3d/README.md](../../deploy/k3d/README.md)); Prometheus maps node → region
for the dashboard.

## CPU load

A background thread works in short slices: busy for `CPU_LOAD × 100 ms`, then sleeps for
the rest of the 100 ms. Default `CPU_LOAD=0.1` → about 10% of one core per pod.

Why: an idle pod uses ~0 CPU, so its estimated energy and emissions would be ~0 and the
dashboard would show nothing. A small steady load makes "same work, different region →
different gCO2" visible.

## Metrics

| Metric                    | Labels        | Meaning                         |
| ------------------------- | ------------- | ------------------------------- |
| `demo_info`               | `pod`, `node` | always 1; shows where it runs   |
| `demo_requests_total`     | `path`        | HTTP requests served            |
| `demo_busy_seconds_total` | —             | CPU time spent by the load loop |

## Configuration (environment variables)

| Variable    | Default | Meaning                                 |
| ----------- | ------- | --------------------------------------- |
| `CPU_LOAD`  | `0.1`   | fraction of one core to keep busy (0–1) |
| `POD_NAME`  | —       | set by Kubernetes (Downward API)        |
| `NODE_NAME` | —       | set by Kubernetes (Downward API)        |
| `PORT`      | `8000`  | HTTP port                               |

## Kubernetes (chart `deploy/helm/demo/`)

| Setting         | Value                                           | Why                                                                                                                        |
| --------------- | ----------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| label           | `carbon-aware: "true"` on the Deployment        | the region-scheduler finds and moves it (rule 6)                                                                           |
| `affinity`      | **not set** by the chart                        | the scheduler owns it; `helm upgrade` must not reset it                                                                    |
| `nodeSelector`  | not set                                         | same reason                                                                                                                |
| `replicas`      | `2`                                             | one pod can stop while the other serves → zero downtime                                                                    |
| update strategy | `RollingUpdate`, `maxUnavailable: 0`            | a region move starts new pods before old ones stop                                                                         |
| `preStop` sleep | 5 s before the container stops                  | keeps answering while Service routing drops the pod; without it the first move test lost 2 requests                        |
| probes          | `/health` readiness + liveness                  | as carbon-service                                                                                                          |
| resources       | requests `100m` CPU / `32Mi`, limit `128Mi`     | matches the 10% load                                                                                                       |
| security        | non-root, read-only filesystem, no capabilities | as carbon-service                                                                                                          |
| Service         | ClusterIP `demo:8000`                           | in-cluster only                                                                                                            |
| ServiceMonitor  | `demo`, port `http`, path `/metrics`            | Prometheus scrapes both pods (step 8); created only if the Operator CRDs exist, so deploy again after `make monitoring-up` |

**Until the scheduler exists (step 6)** the pods have no placement rule, so Kubernetes may
put them on any node, including `platform`. That is expected; step 6 pins them to the
best region.

## Code layout

```
services/demo/
  pyproject.toml, uv.lock, Dockerfile, .dockerignore
  app/
    main.py       FastAPI app: /, /health, /metrics, starts the load thread
    load.py       CPU load loop
  tests/
    test_load.py  busy/idle split of one slice
```

## Tests

The service has no business logic, so there is one small test: the busy/idle split for
a given `CPU_LOAD` (including 0 and values outside 0–1). It also keeps the CI `pytest`
step meaningful for this service.

## Run

```sh
make dev SERVICE=demo            # Docker, http://localhost:8000
make deploy SERVICE=demo         # into the k3d cluster
kubectl -n carbon-portal get pods -o wide # which node each pod is on
```

## Done when (tested locally before merge)

- `make deploy SERVICE=demo` → 2 pods `Running`.
- **Manual move** (simulates the region-scheduler of step 6) — pin to `south`:

  ```sh
  kubectl -n carbon-portal patch deployment demo --type merge -p \
    '{"spec":{"template":{"spec":{"affinity":{"nodeAffinity":{"requiredDuringSchedulingIgnoredDuringExecution":{"nodeSelectorTerms":[{"matchExpressions":[{"key":"region","operator":"In","values":["south"]}]}]}}}}}}}'
  kubectl -n carbon-portal get pods -o wide -w
  ```

  New pods start on `k3d-carbon-portal-agent-2`, old pods stop only after the new ones
  are Ready. A curl loop on `/` keeps answering during the move (zero downtime).

- Same for `west` and `central`.
- `make deploy SERVICE=demo` after a move keeps the pods in the chosen region
  (the chart does not overwrite `affinity`).
