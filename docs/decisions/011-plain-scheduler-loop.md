# 011. Plain Python scheduler loop, no CRD/KEDA yet

- Status: Accepted; the global policy is changed by [045](045-move-classes-and-staggered-moves.md) (move classes, waves)
- Date: 2026-10-20

## Context

Something must apply the region decision to running workloads. Options: a full
Kubernetes operator with a Custom Resource Definition (CRD — a custom object type
added to Kubernetes), KEDA (an add-on that scales replica counts from external
signals), or a simple control loop.

## Decision

The **region-scheduler** is a small Python service that runs a loop every 60 seconds:

1. `GET /regions` from the carbon-service (scores, carbon, price).
2. Pick the best region and apply the anti-flapping rules (006).
3. List Deployments labeled `carbon-aware: "true"` and patch their
   `spec.template.spec.affinity.nodeAffinity` to require `region=<best>`.
   Kubernetes then performs a rolling update onto the new region's node.
4. Expose metrics: current region per workload, number of moves, last move time.

It uses the official `kubernetes` Python client and a ServiceAccount whose RBAC role
allows only get/list/patch on Deployments.

## Why

- Easiest design to build, test (mock the client) and explain in 5 minutes.
- A CRD/operator adds a new API type, a framework and more failure modes, with no
  benefit for one global policy.
- KEDA scales replica _counts_; it does not choose regions. It will be added later
  for queue-based workers (scale on queue length + carbon).

## Trade-offs

- The policy is global (one best region for all carbon-aware workloads). Per-workload
  policies would justify a CRD later (new decision).
- The 60 s loop means up to about 1 minute reaction delay — fine, grid data changes
  every 15 minutes.
- If the carbon-service is unreachable, the scheduler keeps the current placement
  (fail-safe: no moves without data).
