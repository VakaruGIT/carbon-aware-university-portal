# Architecturally Significant Use Cases

Use cases that shape the architecture. Each one forces a structural decision
(linked). Diagram: [use-case.puml](diagrams/use-case.puml).

Actors: **Operator** (runs the platform, presents the demo), **Developer** (pushes
code), **Grid data API** (Energy-Charts), **Kubernetes**. Later: Student, Teacher,
Admin, Sensor.

---

## UC1 — Carbon rises in the current region, workloads move

- **Trigger:** new grid data shows the current region's score is worse than another
  region's by at least the minimum gap.
- **Flow:**
  1. carbon-service polls Energy-Charts, computes gCO2/kWh and price per region,
     recalculates scores.
  2. region-scheduler (every 60 s) reads `/regions`, finds a better region.
  3. Anti-flapping check: gap ≥ 0.15 and last move older than `MIN_STAY_SECONDS`.
  4. Scheduler patches `nodeAffinity` of every `carbon-aware=true` Deployment.
  5. Kubernetes rolls pods onto the new region's node; old pods stop only after new
     ones are ready.
  6. Metrics: `scheduler_moves_total` increments, dashboard shows the move.
- **Quality attributes:** sustainability (N1), zero downtime (N3), stability (N5).
- **Decisions:** [003](decisions/003-k3d-regions-as-node-labels.md),
  [006](decisions/006-region-score-anti-flapping.md),
  [011](decisions/011-plain-scheduler-loop.md).
- **Sequence:** [seq-region-move.puml](diagrams/seq-region-move.puml)

## UC2 — Electricity price spike causes a move

- Same flow as UC1, but the change comes from the price signal (30% weight).
- Shows the combined score is not carbon-only.
- **Decision:** [006](decisions/006-region-score-anti-flapping.md).

## UC3 — Grid data API fails, platform keeps working

- **Trigger:** Energy-Charts returns an error, times out, or HTTP 429.
- **Flow:**
  1. carbon-service keeps the last good value per region, marks `source=cache`.
  2. `region_data_age_seconds` keeps growing; dashboard shows stale data.
  3. Scheduler keeps working on cached scores. If carbon-service itself is
     unreachable, the scheduler makes **no move**.
  4. Next successful poll restores `source=live`.
- **Quality attributes:** resilience (N7, N8).
- **Decision:** [005](decisions/005-energy-charts-data-source.md).
- **Sequence:** [seq-api-fallback.puml](diagrams/seq-api-fallback.puml)

## UC4 — Demo override during the presentation

- **Trigger:** operator presses a scenario button on the showcase page
  (`http://demo.localhost:8080`), or runs `POST /override` on carbon-service.
- **Flow:** carbon-service returns forced values (south = clean and cheap, others
  dirty); scheduler (demo mode, 60 s minimum stay) moves workloads within about a
  minute; the page shows the move on the map and in the history; "Back to live" clears
  the override.
- **Why significant:** live grid data changes slowly (15 min resolution, 2 h lag), so
  the presentation needs a controllable trigger without changing any code path except
  the data input.
- **Decisions:** [005](decisions/005-energy-charts-data-source.md),
  [016](decisions/016-showcase-ui.md).

## UC5 — Developer merges to main, change is deployed automatically

- **Flow:**
  1. Developer opens a PR → CI runs ruff + pytest + Docker build.
  2. PR merged to main (merge commit) → CI repeats and pushes images
     `ghcr.io/dumitrulunic/<service>:<sha>` to GHCR.
  3. CD workflow on the self-hosted runner runs `helm upgrade --install` with the
     new tag and waits for the rollout.
  4. The region chosen by the scheduler is kept (charts do not set affinity).
- **Quality attributes:** delivery (N9), quality (N10).
- **Decisions:** [004](decisions/004-helm.md), [009](decisions/009-ci-cd-github-actions.md).
- **Sequence:** [seq-ci-cd.puml](diagrams/seq-ci-cd.puml)

## UC6 — Operator monitors carbon, cost and placement

- Grafana dashboard shows: carbon and price per region, scores, data age and source,
  current region per workload, move timeline, estimated W and gCO2/h per workload.
- **Quality attributes:** observability (N2, N11).
- **Decision:** [008](decisions/008-energy-estimation-not-kepler.md).

---

## Planned (later stages)

| ID   | Use case                                                         | Why it matters architecturally                                                        |
| ---- | ---------------------------------------------------------------- | ------------------------------------------------------------------------------------- |
| UC7  | Student scans the rotating QR code at class start                | Critical, peak load at class start → never moved away for carbon, fixed min replicas. |
| UC8  | Smoke sensor crosses threshold → alarm to people in the building | Safety-critical, event-driven (MQTT) path, must ignore carbon.                        |
| UC9  | Admin requests next semester's timetable with a deadline         | Deferrable heavy compute → queue + run in green window, forced run near deadline.     |
| UC10 | Nightly attendance anomaly scan                                  | Deferrable batch → carbon-aware worker scaling (KEDA + RabbitMQ).                     |
| UC11 | High carbon everywhere → non-critical services scale down        | Graceful degradation by service criticality.                                          |
