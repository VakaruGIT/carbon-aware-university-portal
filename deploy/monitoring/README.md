# Monitoring (Prometheus + Grafana)

Roadmap step 8. Decisions: [004 — Helm](../../docs/decisions/004-helm.md),
[007 — platform components never move](../../docs/decisions/007-stateless-moves-stateful-home.md),
[008 — energy estimate](../../docs/decisions/008-energy-estimation-not-kepler.md).
Next step: 9 — recording rules and the Grafana dashboard (built on this stack).

Installs the metrics stack on the platform node and makes it collect everything the
dashboard of step 9 needs. This step ends when the data is **in Prometheus**; the
dashboard itself is step 9. No new decision file: the tool (`kube-prometheus-stack`) is
already named in decision 004, and the settings below are configuration of it.

## What gets installed

One Helm release of the official `kube-prometheus-stack` chart (version pinned in the
Makefile, not "latest"), release `monitoring`, namespace `monitoring`, settings in
[`values.yaml`](values.yaml).

| Component                                                | Kept? | Why                                                                                         |
| -------------------------------------------------------- | ----- | ------------------------------------------------------------------------------------------- |
| Prometheus                                               | yes   | stores and queries the metrics                                                              |
| Prometheus Operator                                      | yes   | turns `ServiceMonitor` objects into scrape config                                           |
| Grafana                                                  | yes   | dashboards (step 9)                                                                         |
| kube-state-metrics                                       | yes   | pod → node and node → region labels, needed for the energy join in decision 008             |
| kubelet / cAdvisor                                       | yes   | CPU and memory per container (`container_cpu_usage_seconds_total`, `..._working_set_bytes`) |
| Alertmanager                                             | no    | no alerts in the MVP; saves RAM                                                             |
| node-exporter                                            | no    | host metrics are not part of the energy formula                                             |
| etcd, scheduler, controller-manager, kube-proxy scraping | no    | k3s does not expose them; the targets would be permanently down                             |

## Placement

Everything runs on the platform node (`nodeSelector: role=platform`), as decision 007
requires: monitoring never moves with the regions. Prometheus is stateful, so its
volume stays on the platform node too, like Postgres later.

## How the energy formula gets its data

Decision 008 needs three joins. This is where each input comes from:

| Input                           | Metric                                                    | Source                                  |
| ------------------------------- | --------------------------------------------------------- | --------------------------------------- |
| CPU per pod                     | `container_cpu_usage_seconds_total`                       | kubelet / cAdvisor                      |
| Memory per pod                  | `container_memory_working_set_bytes`                      | kubelet / cAdvisor                      |
| Node of a pod                   | `kube_pod_info{node}`                                     | kube-state-metrics                      |
| Region of a node                | `kube_node_labels{label_region}`                          | kube-state-metrics, **needs allowlist** |
| Carbon, price, score per region | `region_carbon_gco2_kwh{region}` and the other `region_*` | carbon-service                          |

kube-state-metrics exports **no** node labels by default. `values.yaml` sets
`kube-state-metrics.metricLabelsAllowlist: ["nodes=[region,role]"]`; without it
`kube_node_labels{label_region}` is empty and step 9 cannot work.

## What Prometheus scrapes

| Target                                                    | How                                                     | Added in |
| --------------------------------------------------------- | ------------------------------------------------------- | -------- |
| kubelet / cAdvisor, kube-state-metrics, Operator, Grafana | built into the chart                                    | step 8   |
| carbon-service                                            | `ServiceMonitor` in its chart (`/metrics`, port `http`) | step 8   |
| demo                                                      | `ServiceMonitor` in its chart                           | step 8   |
| region-scheduler                                          | `ServiceMonitor` in its chart                           | step 7   |

- The `ServiceMonitor` template is added to the `carbon-service` and `demo` charts (the
  carbon-service chart README already promises it). It is wrapped in
  `.Capabilities.APIVersions.Has "monitoring.coreos.com/v1"`, so the charts still
  install and `helm lint` still passes where the Operator CRDs do not exist yet.
- Prometheus is set to select `ServiceMonitor`s from **all namespaces and without a
  release label** (`serviceMonitorSelectorNilUsesHelmValues: false`). Our services live
  in `carbon-portal`, the stack in `monitoring`; without this setting Prometheus would
  ignore them.
- Scrape interval 30 s (chart default).

## Settings

| Setting                | Value                                                                                             | Why                                                                                                                              |
| ---------------------- | ------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| Namespace              | `monitoring`                                                                                      | separate from the portal services in `carbon-portal`                                                                             |
| Retention              | 3 days                                                                                            | the demo needs hours, not weeks; keeps RAM and disk small                                                                        |
| Prometheus storage     | PersistentVolumeClaim `5Gi`, k3s `local-path` storage class                                       | metrics survive pod restarts, `helm upgrade` and `make monitoring-down`; pinned to the platform node by the pod's `nodeSelector` |
| Grafana dashboards     | sidecar loads `ConfigMap`s labelled `grafana_dashboard: "1"`                                      | step 9 ships the dashboard as a ConfigMap in the repo                                                                            |
| Grafana URL            | `http://grafana.localhost:8080` (Traefik ingress of k3s, host port 8080 from `cluster.yaml`)      | no port-forward needed                                                                                                           |
| Grafana admin password | Kubernetes Secret `grafana-admin`, created by `make monitoring-up` with a random value if missing | CLAUDE.md rule 8: no secrets in the repo                                                                                         |
| Resources              | requests and limits set for every component                                                       | the whole stack stays under about 1 GB on a 16 GB laptop                                                                         |

Rough memory use: Prometheus ≈ 400–600 MB, Grafana ≈ 150–200 MB, Operator and
kube-state-metrics ≈ 50 MB each → about 0.7–1 GB on top of the cluster's 1.1 GB.
Disk: at most 5 GB for the metrics volume (3 days of retention is far below that).

**What persists:** Prometheus data only. Grafana keeps nothing: its dashboards come from
`ConfigMap`s in the repo (step 9), so there is nothing to lose. The volume lives inside
the k3d node container, so `make cluster-down` deletes it with the cluster.

## Commands (Makefile)

| Command                 | What it does                                                                                                                                     |
| ----------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| `make monitoring-up`    | add the Helm repo, create the namespace and the `grafana-admin` Secret if missing, `helm upgrade --install` with `values.yaml`, wait until ready |
| `make monitoring-down`  | uninstall the release; the namespace, the metrics volume and the Secret stay (CRDs stay)                                                         |
| `make grafana-password` | print the Grafana admin password from the Secret                                                                                                 |

## Files

```
deploy/monitoring/
  README.md     this file
  values.yaml   settings for kube-prometheus-stack
deploy/helm/carbon-service/templates/servicemonitor.yaml   new
deploy/helm/demo/templates/servicemonitor.yaml             new
Makefile                                                   monitoring-up / -down / grafana-password
```

Also touched in the same PR: `deploy/helm/carbon-service/README.md` (the "added in
step 8" note becomes real), `services/demo/README.md`, `deploy/k3d/README.md` (what runs
on the platform node), roadmap and `TODO.md` (status).

## Tests

No automated tests: this step is configuration, like the k3d cluster. CI already runs
`helm lint` on every chart and `prettier` on `values.yaml`. The manual check below is
the test.

## Done when (tested locally before merge)

With `make cluster-up`, `make deploy SERVICE=carbon-service` and
`make deploy SERVICE=demo` already done, and then `make monitoring-up`:

1. All pods in `monitoring` are `Running` and on the `platform` node.
2. In Prometheus → Status → Targets, every target is **UP**: kubelet, cAdvisor,
   kube-state-metrics, `carbon-service`, `demo`.
3. These queries return data:
   - `region_carbon_gco2_kwh` → 3 series (`west`, `central`, `south`)
   - `kube_node_labels{label_region!=""}` → 3 series
   - `rate(container_cpu_usage_seconds_total{namespace="carbon-portal", pod=~"demo.*"}[2m])`
     → about 0.1 per pod (the demo's `CPU_LOAD`)
   - `kube_pod_info{namespace="carbon-portal", pod=~"demo.*"}` → shows the node of each pod
4. `http://grafana.localhost:8080` opens; login works with `make grafana-password`.
5. `make deploy SERVICE=demo` again, after the stack is installed, still works (the
   `ServiceMonitor` does not break the chart).
6. **Persistence:** note a metric value from an hour ago, then delete the Prometheus pod
   (`kubectl -n monitoring delete pod prometheus-monitoring-kube-prometheus-prometheus-0`)
   and run `make monitoring-down` + `make monitoring-up`. The same old value is still
   there, the PVC is `Bound`, and the volume is on the `platform` node.

## Trade-offs

- **The volume is local to one node** (`local-path`). If the platform node is lost, the
  history is lost with it; only `cluster-down` or a lost node does that. A real cloud
  would use a replicated or managed volume. Fine for a laptop demo.
- **Grafana has no volume.** Changes made by hand in the Grafana UI are lost on restart;
  dashboards are changed in the repo instead (dashboards as code).
- **Prometheus is one pod** — no high availability, same reasoning as the single
  Postgres in decision 013.
- **Changes two existing charts** (`carbon-service`, `demo`). The changes are one new
  template each and no change to existing templates or values behaviour; Dima should
  look at them in the PR.
- **Estimated, not measured, energy** stays as decided in 008; this step only provides
  the inputs.

Data: Energy-Charts.info (Fraunhofer ISE), prices: Bundesnetzagentur | SMARD.de, CC BY 4.0.
