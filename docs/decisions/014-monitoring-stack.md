# 014. Monitoring: kube-prometheus-stack, persistent Prometheus, Grafana behind Traefik

- Status: Accepted; Tempo for traces is added by [049](049-opentelemetry-tracing-tempo.md); the
  ports are bound to `127.0.0.1` in `deploy/k3d/cluster.yaml` (see Trade-offs)
- Date: 2026-10-26

## Context

Decision 004 says third-party components such as `kube-prometheus-stack` are installed
with Helm. It does not say how the monitoring stack is configured. Step 8 needs three
choices that go beyond "install the chart": where Prometheus keeps its data, how Grafana
is reached, and which parts of the chart we switch off.

## Decision

- **Chart:** `kube-prometheus-stack`, version pinned in the Makefile, release
  `monitoring`, namespace `monitoring`, settings in `deploy/monitoring/values.yaml`.
- **Placement:** every component runs on the platform node (decision 007).
- **Prometheus data store:** a 5Gi PersistentVolumeClaim on the k3s `local-path` storage
  class, retention 3 days. Metrics survive pod restarts and `helm upgrade`. Prometheus
  stays on the platform node, like other stateful components.
- **Grafana access:** the Traefik ingress built into k3s, at
  `http://grafana.localhost:8080`. No second TLS or auth layer: Grafana has its own login,
  with the admin password in a Kubernetes Secret created by `make monitoring-up`
  (CLAUDE.md rule 8). When the gateway of roadmap step 16 exists, Grafana can move behind
  it with a new decision.
- **Grafana has no volume.** Dashboards are code: a `ConfigMap` in the repo, loaded by the
  Grafana sidecar (step 9).
- **Switched off:** Alertmanager, node-exporter, scraping of etcd / scheduler /
  controller-manager / kube-proxy / API server / CoreDNS, and the stock rules and
  dashboards.
- **Scraping our services:** a `ServiceMonitor` in each service chart, created only when
  the Operator CRDs exist.

## Why

- Without a volume the history needed to compare regions over time is lost at every
  restart, and the dashboard of step 9 would start empty each time.
- `local-path` is already in k3s: no new storage component.
- Traefik is already in the cluster and `cluster.yaml` already maps host port 8080, so
  Grafana needs no port-forward and no extra tool.
- The switched-off parts are not used by the energy formula (decision 008), k3s does not
  expose some of them (their targets would be permanently down), and each costs RAM on a
  16 GB laptop.

## Trade-offs

- `local-path` volumes live on one node: if the platform node is lost, the history is
  lost. Acceptable for a laptop demo; a real cloud would use a replicated volume.
- Grafana is served over plain HTTP, protected only by its login. k3d publishes host port
  8080 without a host address (`deploy/k3d/cluster.yaml`), so other machines on the same
  network can reach it too. Binding the port to `127.0.0.1` in `cluster.yaml` would limit
  it to this PC; do that on shared networks. Do not reuse this setup outside the demo.
- One Prometheus pod, no high availability.
- Hand edits in the Grafana UI are lost on restart; they must be made in the repo.
