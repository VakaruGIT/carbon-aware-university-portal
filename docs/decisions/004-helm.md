# 004. Helm for all deployments

- Status: Accepted; CD pulls the image, imports it into k3d and runs `helm upgrade` through
  `make release` by [044](044-cd-pull-and-import.md)
- Date: 2026-10-20

## Context

We deploy our own services and third-party components (Prometheus, Grafana, later
RabbitMQ, Postgres). CD must update image versions automatically.

## Decision

Use **Helm** for everything: one chart per own service in `deploy/helm/<service>/`,
official charts for third-party components (e.g. `kube-prometheus-stack`). CD runs
`helm upgrade --install --set image.tag=<sha>`.

## Why

- One tool and one command style for all deployments.
- The Prometheus + Grafana + exporters stack is practically only installable cleanly
  through its Helm chart.
- `values.yaml` keeps settings out of templates.
- Plain YAML + Kustomize was considered; rejected to keep a single tool.

## Trade-offs

- Helm templates are harder to read than plain YAML; keep charts minimal.
- Helm's 3-way merge keeps fields that a chart never sets. We rely on this: charts of
  carbon-aware services do **not** set `affinity`, so a `helm upgrade` keeps the
  region chosen by the region-scheduler (see 011).
