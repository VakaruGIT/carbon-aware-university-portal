# Local cluster (k3d)

Roadmap step 2. Decision: [003 — k3d, regions as node labels](../../docs/decisions/003-k3d-regions-as-node-labels.md).

A real Kubernetes cluster (k3s) running inside Docker on your PC. One cluster, four
nodes: one platform node and one node per abstract region.

## Nodes

| Kubernetes node              | Docker container | Role                     | Labels           | Runs                                                            |
| ---------------------------- | ---------------- | ------------------------ | ---------------- | --------------------------------------------------------------- |
| `k3d-carbon-portal-server-0` | `platform`       | control plane + platform | `role=platform`  | Prometheus, Grafana, carbon-service, region-scheduler, Postgres |
| `k3d-carbon-portal-agent-0`  | `west`           | region **west** (FR)     | `region=west`    | carbon-aware workloads, when west is best                       |
| `k3d-carbon-portal-agent-1`  | `central`        | region **central** (DE)  | `region=central` | carbon-aware workloads, when central is best                    |
| `k3d-carbon-portal-agent-2`  | `south`          | region **south** (ES)    | `region=south`   | carbon-aware workloads, when south is best                      |

- `make cluster-up` renames the Docker containers (`docker rename`) so Docker Desktop shows
  `platform`, `west`, `central`, `south`. k3d finds its nodes by container labels, so
  kubectl, image import, stop/start and delete keep working (tested). Kubernetes keeps
  k3d's node names; code uses only the labels.

- Platform components select the platform node with `nodeSelector: role=platform`.
- Carbon-aware workloads are placed by the region-scheduler through `nodeAffinity`
  on the `region` label (they never set it themselves — CLAUDE.md rule 6).
- No taints in the MVP: keep it simple. Add a taint later if workloads land on the
  wrong node.

## Settings

| Setting        | Value                                                                  | Why                                                                                                           |
| -------------- | ---------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------- |
| Cluster name   | `carbon-portal`                                                        | used in node names and kube context `k3d-carbon-portal`                                                       |
| k3s version    | pinned in `cluster.yaml`                                               | same version for both team members                                                                            |
| Ingress        | Traefik (built into k3s) kept                                          | also the API gateway with HTTPS at the edge (decision 025)                                                    |
| Host ports     | `127.0.0.1:8080 → 80`, `127.0.0.1:8443 → 443` on the k3d load balancer | open apps at `http://<name>.localhost:8080`; reachable from this PC only, not from the network (decision 014) |
| Kubernetes API | `127.0.0.1:6550`                                                       | fixed port, stable kubeconfig                                                                                 |
| Local images   | `k3d image import`                                                     | no registry needed for local builds; CI images come from GHCR                                                 |
| Config file    | `deploy/k3d/cluster.yaml`                                              | one file, reviewed in PRs, no long CLI flags                                                                  |

Rough memory use: server ≈ 500 MB, each agent ≈ 200 MB → about 1.1 GB before any
workloads.

## Prerequisites

k3d, kubectl, make — see [setup → Prerequisites](../../docs/setup.md#prerequisites).

## Commands (Makefile)

| Command           | What it does                                                                                                       |
| ----------------- | ------------------------------------------------------------------------------------------------------------------ |
| `make up`         | creates the cluster first (step `cluster-up`), then everything else ([setup → Run it](../../docs/setup.md#run-it)) |
| `make cluster-up` | only the cluster: create it from `cluster.yaml`, or start it if it exists, and switch kubectl to it                |
| `make status`     | show nodes with their `role` and `region` labels, and the pods                                                     |
| `make down`       | delete the cluster (all data in it is lost)                                                                        |

`cluster-up` checks first that Docker is running: a stopped Docker would otherwise look like
"no cluster" and k3d would try to create one. After creating, it renames the node containers
in Docker to `platform`, `west`, `central`, `south` (step `cluster-rename`).

## Done when

- `make cluster-up` works on a clean machine with only the prerequisites.
- `make status` shows 4 nodes `Ready`: one `role=platform`, and one each of
  `region=west`, `region=central`, `region=south`.
- `make down` removes everything; `make cluster-up` again recreates it.
- Works for both team members (Windows + Git Bash, macOS).

No automated tests for this step: it is configuration, checked by the commands above.
