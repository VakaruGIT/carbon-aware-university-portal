# 003. Local k3d cluster, regions as node labels

- Status: Accepted
- Date: 2026-10-20

## Context

Everything must run 100% locally (no cloud bill). The sustainability goal needs
several "regions" so workloads can move to where electricity is cleaner or cheaper.

## Decision

- Use **k3d** (k3s inside Docker) for the local Kubernetes cluster.
- One cluster with 1 server node and 3 agent nodes. Each agent node is labeled with
  an abstract region:

  | Region  | Node label       | Real grid it follows            |
  | ------- | ---------------- | ------------------------------- |
  | west    | `region=west`    | France (FR)                     |
  | central | `region=central` | Germany (DE / DE-LU price zone) |
  | south   | `region=south`   | Spain (ES)                      |

- The server node is labeled `role=platform` and runs platform components
  (Prometheus, Grafana, carbon-service, region-scheduler). Platform never moves.
- "Moving to a region" = changing the Deployment's `nodeAffinity` to require
  `region=<name>`.

## Why

- 3 separate clusters would be more realistic but need about 3x the RAM and
  cross-cluster deployment tooling — too heavy for a laptop.
- Node labels keep the same decision logic as real multi-region: in a cloud setup
  each region would be its own cluster and the scheduler would change _which cluster_
  a workload is deployed to instead of which node. Scoring and anti-flapping logic
  stay identical.
- k3d starts in seconds, works on Windows with Docker Desktop, and is easy to
  recreate. kind and minikube were similar; k3d has the simplest node-label config.

## Trade-offs

- All "regions" share the same physical machine, so the real energy use does not
  change when a workload moves. Energy is accounted per region using that region's
  grid data (see 008). This is a simulation and is stated as such.
