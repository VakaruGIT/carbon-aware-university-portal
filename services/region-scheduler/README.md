# region-scheduler

Roadmap step 6 (service) and 7 (chart + RBAC). Decisions:
[006 — score and anti-flapping](../../docs/decisions/006-region-score-anti-flapping.md),
[007 — stateless moves](../../docs/decisions/007-stateless-moves-stateful-home.md),
[011 — plain scheduler loop](../../docs/decisions/011-plain-scheduler-loop.md),
[045 — move classes and staggered moves](../../docs/decisions/045-move-classes-and-staggered-moves.md).
Use case: UC1 in [use-cases.md](../../docs/use-cases.md). Activity diagram:
[activity-uc1-move.puml](../../docs/diagrams/activity/activity-uc1-move.puml).

Moves carbon-aware workloads to the region with the best score. It is the "brain" that
turns carbon-service's recommendation into an actual move. Runs on the platform node and
never moves itself.

## The loop (every 60 s)

1. **Ask** carbon-service: `GET http://carbon-service:8000/regions` → scores + `best_region`.
   If carbon-service does not answer → **no move** this round (N8: no blind moves).
2. **List** Deployments in namespace `carbon-portal` labeled `carbon-aware: "true"`.
3. **For each** Deployment, read its **current region** from its `nodeAffinity`
   (`region In [<x>]`), its **last move time** from the annotation
   `carbon-portal/moved-at`, its **move class** from the label `carbon-aware/class` and whether
   its **rollout** is still running (Deployment status).
4. **Decide** (pure function, decision 006), with the gap and stay of the move class
   (decision 045):

   | Situation                                        | Decision                           |
   | ------------------------------------------------ | ---------------------------------- |
   | no `best_region` (no data)                       | stay                               |
   | Deployment has no region yet (fresh install)     | **move to best** (first placement) |
   | already in the best region                       | stay                               |
   | current region has no score                      | stay (cannot compare)              |
   | `score(current) − score(best) <` the class's gap | stay (not clearly better)          |
   | last move less than the class's stay ago         | stay (too soon)                    |
   | otherwise                                        | **move to best**                   |

   | Class (`carbon-aware/class`) | Gap (`MIN_SCORE_GAP` 0.15 ×) | Stay (`MIN_STAY_SECONDS` 600 s ×) | Services                              |
   | ---------------------------- | ---------------------------- | --------------------------------- | ------------------------------------- |
   | `flexible`                   | 0.5 → 0.075                  | 1 → 10 min                        | anomaly-service, demo                 |
   | `standard` (or no label)     | 1 → 0.15                     | 1 → 10 min                        | the UIs, people, curriculum, schedule |
   | `careful`                    | 2 → 0.30                     | 3 → 30 min                        | auth-service, attendance-service      |

   **Waves (decision 045):** a round moves nothing while a carbon-aware Deployment is still
   rolling out ("waiting: <name> is still rolling out"). Otherwise it moves at most
   `MAX_MOVES_PER_ROUND` (2): `flexible` first, then `standard`, then `careful`, the largest gap
   first. The others wait for a later round ("waiting: 2 moves this round"). Demo mode
   (`values-demo.yaml`, `make demo`) moves 4 per round: the same order and the same class rules,
   about 3 waves instead of 5.

5. **Move** = one patch on the Deployment:
   - `spec.template.spec.affinity.nodeAffinity` → required `region In [<best>]`
   - annotations `carbon-portal/moved-at` (time) and `carbon-portal/moved-from` (old region)

   Kubernetes then does a rolling update: new pods on the new region's node, old pods stop
   only when the new ones are Ready (`maxUnavailable: 0` + `preStop` in the workload's
   chart).

**No state inside the scheduler:** current region and last move time live on the
Deployment itself, so a scheduler restart changes nothing.

**Not moved:** Deployments without the `carbon-aware: "true"` label (carbon-service,
the scheduler, Prometheus, databases — rule 5).

## Why a loop and not a Kubernetes CronJob

A CronJob (a new pod every minute that runs once and exits) would also work: the
scheduler keeps no state, so every run could start fresh. We use one always-running pod
with a loop ([decision 011](../../docs/decisions/011-plain-scheduler-loop.md)) because:

| Topic     | Loop (chosen)                                           | CronJob                                                              |
| --------- | ------------------------------------------------------- | -------------------------------------------------------------------- |
| decisions | same code                                               | same code                                                            |
| metrics   | Prometheus pulls `/metrics` from the running pod        | pod lives seconds, Prometheus misses it → needs an extra Pushgateway |
| cost      | 1 pod always on (~50 MB)                                | 1,440 new pods a day (start, Python + client import, cleanup)        |
| debugging | one log (`kubectl logs -f`), `GET /status` with reasons | logs spread over many short pods, no `/status`                       |
| interval  | any (60 s; shorter in demo if needed)                   | at least 1 minute, start time can drift                              |

**When a CronJob is the better choice:** rare or heavy jobs, e.g. nightly backups,
reports. The attendance anomaly scan (UC10) waits for green power instead, in its own loop.

## Only stateless workloads move

The scheduler moves only Deployments labeled `carbon-aware: "true"`, and only
**stateless** services get that label ([decision 007](../../docs/decisions/007-stateless-moves-stateful-home.md)):

|                     | Stateless (moved)                                                        | Stateful (never moved)                              |
| ------------------- | ------------------------------------------------------------------------ | --------------------------------------------------- |
| keeps data on disk? | no — everything comes from requests / other services                     | yes                                                 |
| examples            | the UIs, auth, people, curriculum, schedule, attendance, anomaly, `demo` | PostgreSQL                                          |
| moving it           | start a new copy on another node, stop the old one                       | data is on the old node's disk → copy, risk of loss |

## API

| Method | Path       | What it does                                                                                |
| ------ | ---------- | ------------------------------------------------------------------------------------------- |
| `GET`  | `/health`  | `{"status": "ok"}` — Kubernetes probes                                                      |
| `GET`  | `/metrics` | Prometheus metrics                                                                          |
| `GET`  | `/status`  | `settings` in use and the last decision per Deployment (region, target, reason), for humans |

## Metrics

| Metric                                  | Labels                     | Meaning                                      |
| --------------------------------------- | -------------------------- | -------------------------------------------- |
| `scheduler_workload_region`             | `deployment`, `region`     | 1 for the region each workload is in         |
| `scheduler_moves_total`                 | `deployment`, `from`, `to` | moves done                                   |
| `scheduler_last_move_timestamp_seconds` | `deployment`               | time of the last move                        |
| `scheduler_carbon_service_up`           | —                          | 1 if the last `/regions` call worked         |
| `scheduler_last_run_timestamp_seconds`  | —                          | time of the last loop (detects a stuck loop) |

## Configuration (environment variables)

| Variable              | Default                      | Meaning                                  |
| --------------------- | ---------------------------- | ---------------------------------------- |
| `CARBON_SERVICE_URL`  | `http://carbon-service:8000` | where to ask for scores                  |
| `LOOP_SECONDS`        | `60`                         | time between decisions (N6)              |
| `MIN_SCORE_GAP`       | `0.15`                       | how much better the best region must be  |
| `MIN_STAY_SECONDS`    | `600`                        | minimum time between moves (demo: `60`)  |
| `MAX_MOVES_PER_ROUND` | `2`                          | moves per round, in waves (decision 045) |
| `NAMESPACE`           | from the pod (Downward API)  | where to look for Deployments            |

## Permissions (RBAC, in the chart)

The scheduler talks to the Kubernetes API with its own ServiceAccount. Least privilege:

- a **Role** (one namespace, `carbon-portal`), not a ClusterRole
- only `get`, `list`, `patch` on `deployments` (N13) — no create, no delete, no pods, no secrets

## Code layout

```
services/region-scheduler/
  app/
    decide.py     the decision table above (pure function)
    cluster.py    Kubernetes API wrapper: list carbon-aware Deployments, patch one
    loop.py       one round: ask carbon-service → decide → patch; updates metrics
    main.py       FastAPI app (/health, /metrics, /status), starts the loop thread
    tracing.py    OpenTelemetry traces to Tempo (decision 049)
  tests/
```

## Vital tests

No cluster, no network: the Kubernetes API and carbon-service are faked.

| Test                    | Checks                                                        |
| ----------------------- | ------------------------------------------------------------- |
| decide                  | every row of the decision table                               |
| carbon-service down     | no patch at all                                               |
| patch builder           | exact `nodeAffinity` + annotations sent to Kubernetes         |
| only carbon-aware moved | Deployments without the label are never patched               |
| move classes            | own gap and stay per class; unknown label = standard          |
| waves                   | at most 2 moves, flexible first; nothing while a rollout runs |

### Decision test cases (`tests/test_decide.py`)

Scores used: `west` 0.0 (best), `south` 0.10, `central` 1.0. Gap 0.15, stay 600 s.

| Current           | Best | Last move              | Expected | Rule                           |
| ----------------- | ---- | ---------------------- | -------- | ------------------------------ |
| west              | —    | —                      | stay     | no data                        |
| —                 | west | 1 s ago                | **move** | first placement (time ignored) |
| west              | west | —                      | stay     | already in best region         |
| south             | west | —                      | stay     | gap 0.10 < 0.15                |
| central           | west | —                      | **move** | clear win (gap 1.0)            |
| central           | west | 100 s ago              | stay     | too soon (< 600 s)             |
| central           | west | 700 s ago              | **move** | long enough                    |
| central, no score | west | —                      | stay     | cannot compare                 |
| central           | west | 100 s ago, demo (60 s) | **move** | demo mode                      |

Plus: the reason text says why (e.g. `west better by 0.10 < 0.15`).

Regions are a `Region` enum (`west`, `central`, `south`), not plain strings.

## Run

```sh
make deploy SERVICE=region-scheduler
kubectl -n carbon-portal logs deploy/region-scheduler -f
```

Outside the cluster it can run with your kubeconfig (`uv run uvicorn app.main:app`),
useful for debugging.

## Why waves and classes, not one move for all

Services differ, so they do not all move in the same round. Batch work
(anomaly-service, demo) follows even small wins and moves first, auth-service and the mobile part
of attendance only follow clear wins and move last, and each wave waits until the last one is
rolled out. A broken target region then stops after the first wave instead of leaving every
service Pending, and auth-service is not rolling while all the others fetch its public key.
