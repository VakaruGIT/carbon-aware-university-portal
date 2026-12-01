# 037. Critical services: a pinned anchor Deployment next to the carbon-aware one

- Status: Superseded by [055](055-attendance-moves-without-anchor.md)
- Date: 2026-11-07
- Supersedes the "critical services" part of [decision 007](007-stateless-moves-stateful-home.md)
  (the rest of 007 stays).

## Context

CLAUDE.md rule 4 and spec N4: critical services (attendance, alarm) are never scaled down or
moved away completely for carbon; they keep at least one replica in place. Decision 007 says
"at least 1 replica in their current region while extra replicas follow the green region".

The region-scheduler cannot do that (decision 011, UC7 "Open"): it sets one required
`nodeAffinity` on a whole Deployment, so all replicas of a Deployment move together. Kubernetes
has no per-replica affinity. attendance-service (decision 038) is the first critical service, so
the mechanism is decided now, before its chart.

## Decision

The chart of a critical service renders **two Deployments from the same pod template**, behind
**one Service**:

| Deployment      | Label `carbon-aware` | Replicas  | Placement                                                                       |
| --------------- | -------------------- | --------- | ------------------------------------------------------------------------------- |
| `<name>`        | `"true"`             | 2 (value) | none in the chart: the region-scheduler owns its `nodeAffinity` (rule 6)        |
| `<name>-anchor` | not set              | 1 (fixed) | chart sets required `nodeAffinity` `region In [<anchor.region>]`; never patched |

- `anchor.region` is a chart value (default `central`), never a country in code (rule 7). The
  anchor stays there whatever the carbon or the price.
- Pods of both carry `app.kubernetes.io/name: <name>`; the Service selects only that label, so
  requests go to all replicas. Each Deployment's selector adds
  `app.kubernetes.io/component: mobile` or `anchor`, so the two never adopt each other's pods.
- The anchor rolls with `maxUnavailable: 0`, `maxSurge: 1` like every service; its new pod lands
  in the same region.
- A `PodDisruptionBudget` with `minAvailable: 1` over all pods of the service keeps one pod up
  during a node drain.
- **region-scheduler does not change.** It lists only `carbon-aware: "true"` Deployments, so it
  never sees the anchor. Any later carbon rule that scales down (UC11) works on the same label and
  skips the anchor too.
- Chart tests check: two Deployments with one template, the anchor has the affinity and no
  `carbon-aware` label, the mobile one has the label and no affinity, distinct selectors, the
  Service selects both, the PDB.

alarm-service will copy the same chart pattern.

## Why

- **No change to the region-scheduler.** It stays one simple loop with one rule ("move labelled
  Deployments"), owned by Dima; the critical rule lives in the chart of the critical service.
- **A required pin, not a soft one.** The alternative was a `critical` label that makes the
  scheduler write a preferred (soft) `nodeAffinity` and a PDB on one Deployment. Soft affinity
  is only a hint at scheduling time: after a rolling update every replica can end up in the
  green region, which is exactly what rule 4 forbids. Two Deployments give a guarantee.
- **A fixed anchor region, not "the current region".** The current region keeps changing; tracking
  it would need state or new logic in the scheduler. A fixed region is simple to explain and to
  test, and gives the same safety: one replica that never moves.
- **Same template.** Both Deployments render from one Helm helper, so image, env and probes cannot
  drift between them.

## Trade-offs

- The anchor runs in its region also when that region is the dirtiest: one pod's energy is spent
  on safety (decision 007: "safety beats carbon").
- The Service spreads requests over all pods, so part of the traffic is always served from the
  anchor region.
- Two Deployments per critical service in `kubectl get deploy` and in the Grafana dashboard; the
  scheduler's metrics show only the mobile one.
- If the anchor region's node is down, the anchor pod is `Pending`; the mobile replicas keep
  serving. Revisit if regions ever become separate clusters.
