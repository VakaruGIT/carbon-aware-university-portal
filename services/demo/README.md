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

| Method | Path         | What it does                                          |
| ------ | ------------ | ----------------------------------------------------- |
| `GET`  | `/`          | the showcase page (below)                             |
| `GET`  | `/api/where` | `{"pod": "...", "node": "...", "uptime_seconds": 42}` |
| `GET`  | `/health`    | `{"status": "ok"}` — Kubernetes probes                |
| `GET`  | `/metrics`   | Prometheus metrics                                    |

The **region** is not in the answer: Kubernetes does not give a pod its node's labels.
The node name is enough (`k3d-carbon-portal-agent-2` = `south`, see
[deploy/k3d/README.md](../../deploy/k3d/README.md)); Prometheus maps node → region
for the dashboard.

## Showcase page (roadmap step 12)

Decision: [016 — showcase page in the demo service](../../docs/decisions/016-showcase-ui.md).
Open `http://demo.localhost:8080` during the presentation.

```
+--------------------------------------------------------------+
|  real map (Leaflet + OpenStreetMap)                          |
|     ( west )  France        ( central ) Germany              |
|     28 g · 130 € · 0.30     238 g · 85 € · 0.72              |
|                 ( south ) Spain   <- demo is HERE   BEST     |
|                 77 g · 91 € · 0.21                           |
|  last decision: "south better by 0.51 >= 0.15"               |
|  [South clean] [West clean] [Central clean]                  |
|  [Price spike here] [Close call] [Back to live]              |
|  History: 17:59 west → south · 17:53 central → west …        |
|  Served by pod demo-xyz on node k3d-carbon-portal-agent-2    |
+--------------------------------------------------------------+
```

The page polls `GET /api/showcase` every 3 s. After a button, demo moves within about a
minute (scheduler in demo mode, `values-demo.yaml`).

### Showcase API

| Method | Path                   | What it does                                                                                                |
| ------ | ---------------------- | ----------------------------------------------------------------------------------------------------------- |
| `GET`  | `/`                    | the page (static HTML + JS + Leaflet, all inside the image)                                                 |
| `GET`  | `/api/showcase`        | regions (carbon, price, score, source, map point), current region, last decision, history, serving pod/node |
| `POST` | `/api/scenario/{name}` | apply a scenario (table below)                                                                              |
| `GET`  | `/api/tour`            | the steps of the guided tour, for the region demo runs in now (below)                                       |

### Scenarios (buttons)

| Button           | Override sent to carbon-service                                         | Expected result                                 |
| ---------------- | ----------------------------------------------------------------------- | ----------------------------------------------- |
| South clean      | south 10 g / 10 €; west, central 500 g / 150 €                          | demo moves to south                             |
| West clean       | same, west clean                                                        | demo moves to west                              |
| Central clean    | same, central clean                                                     | demo moves to central                           |
| Price spike here | demo's current region: live carbon, price 400 €; others live            | shows the 30% price weight; moves if gap ≥ 0.15 |
| Close call       | current region 100 g / 80 €, one other 90 g / 78 €, third 300 g / 150 € | **no move** (gap 0.04 < 0.15): anti-flapping    |
| Back to live     | `DELETE /override`                                                      | live Energy-Charts data again                   |

### Demo mode (roadmap steps 42, 43)

**Before the talk:** `make demo`. It puts the scheduler in demo mode (60 s between moves), runs
the AI scan, prints the logins to use (a teacher with warnings, a student of their class, the
admin) and opens the showcase, Grafana and the three UIs. Log in once in each tab.
`make demo-off` goes back to live data and the normal 10 min stay.

**During the talk:** **Enter demo** on the showcase page, and the same button in the Teacher,
Student and Admin UIs (their READMEs list the steps). Each **Next** applies one scenario and
highlights one part of the page with a small box. **Exit demo** (or Esc) goes back to live data.

| #   | Highlight     | Box text                                                    |
| --- | ------------- | ----------------------------------------------------------- |
| 1   | region scores | Live carbon and price for 3 regions. Lower score is better. |
| 2   | map           | Region A gets clean power. The services move there.         |
| 3   | last decision | Another region is only a bit better. No move: no flapping.  |
| 4   | map           | Now region B is cleanest. The services follow.              |
| 5   | region scores | Price counts 30 %. A price spike alone may not move them.   |
| 6   | history       | Every move is recorded. Back to live data.                  |

A and B are chosen when the demo starts, so both moves really happen (`GET /api/tour`). A
presentation clicker works too: it sends PageDown or the right arrow, which act as Next.
`make demo` runs `deploy/demo/demo.py` (standard library only), tested in `deploy/tests`.

### Where the data comes from

| On the page            | Source                                                               |
| ---------------------- | -------------------------------------------------------------------- |
| carbon, price, score   | carbon-service `GET /regions`                                        |
| current region, reason | region-scheduler `GET /status`                                       |
| history of moves       | Prometheus: `scheduler_workload_region{deployment="demo"}`, last 6 h |
| served by pod / node   | this pod (Downward API)                                              |

If one source is down, only its part of the page shows "not available".

### Extra configuration

| Variable             | Default                                                        | Meaning                                         |
| -------------------- | -------------------------------------------------------------- | ----------------------------------------------- |
| `CARBON_SERVICE_URL` | `http://carbon-service:8000`                                   | regions + override                              |
| `SCHEDULER_URL`      | `http://region-scheduler:8000`                                 | current region + reason                         |
| `PROMETHEUS_URL`     | `http://monitoring-kube-prometheus-prometheus.monitoring:9090` | history (check name after `make monitoring-up`) |
| `MAP_POINTS`         | west 48.86,2.35 · central 50.11,8.68 · south 40.42,-3.70       | circle position per region                      |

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

| Setting         | Value                                              | Why                                                                                                                        |
| --------------- | -------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| label           | `carbon-aware: "true"` on the Deployment           | the region-scheduler finds and moves it (rule 6)                                                                           |
| `affinity`      | **not set** by the chart                           | the scheduler owns it; `helm upgrade` must not reset it                                                                    |
| `nodeSelector`  | not set                                            | same reason                                                                                                                |
| `replicas`      | `2`                                                | one pod can stop while the other serves → zero downtime                                                                    |
| update strategy | `RollingUpdate`, `maxUnavailable: 0`               | a region move starts new pods before old ones stop                                                                         |
| `preStop` sleep | 5 s before the container stops                     | keeps answering while Service routing drops the pod; without it the first move test lost 2 requests                        |
| probes          | `/health` readiness + liveness                     | as carbon-service                                                                                                          |
| resources       | requests `100m` CPU / `32Mi`, limit `128Mi`        | matches the 10% load                                                                                                       |
| security        | non-root, read-only filesystem, no capabilities    | as carbon-service                                                                                                          |
| Service         | ClusterIP `demo:8000`                              | in-cluster only                                                                                                            |
| Ingress         | `demo.localhost` → Service `demo`, class `traefik` | showcase page at `http://demo.localhost:8080`; host port bound to 127.0.0.1, so only this PC can open it                   |
| ServiceMonitor  | `demo`, port `http`, path `/metrics`               | Prometheus scrapes both pods (step 8); created only if the Operator CRDs exist, so deploy again after `make monitoring-up` |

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
  are Ready. A curl loop on `/api/where` keeps answering during the move (zero downtime).

- Same for `west` and `central`.
- `make deploy SERVICE=demo` after a move keeps the pods in the chosen region
  (the chart does not overwrite `affinity`).
