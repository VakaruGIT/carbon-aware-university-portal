# Monitoring (Prometheus + Grafana + Tempo)

Roadmap step 8. Decisions: [004 — Helm](../../docs/decisions/004-helm.md),
[007 — only stateless services move](../../docs/decisions/007-stateless-moves-stateful-home.md),
[008 — energy estimate](../../docs/decisions/008-energy-estimation-not-kepler.md),
[014 — monitoring stack](../../docs/decisions/014-monitoring-stack.md),
[049 — tracing with Tempo](../../docs/decisions/049-opentelemetry-tracing-tempo.md).
The recording rules and the Grafana dashboard on top of it: [carbon-dashboard](../helm/carbon-dashboard/README.md).

Installs the metrics stack on the platform node and makes it collect everything the
dashboard needs. The dashboard itself is the carbon-dashboard chart. Why Prometheus keeps its data on a volume, how Grafana is
reached and what is switched off: decision 014.

## What gets installed

One Helm release of the official `kube-prometheus-stack` chart (version pinned in the
Makefile, not "latest"), release `monitoring`, namespace `monitoring`, settings in
[`values.yaml`](values.yaml).

| Component                                                | Kept? | Why                                                                                         |
| -------------------------------------------------------- | ----- | ------------------------------------------------------------------------------------------- |
| Prometheus                                               | yes   | stores and queries the metrics                                                              |
| Prometheus Operator                                      | yes   | turns `ServiceMonitor` objects into scrape config                                           |
| Grafana                                                  | yes   | dashboards (carbon-dashboard chart)                                                         |
| kube-state-metrics                                       | yes   | pod → node and node → region labels, needed for the energy join in decision 008             |
| kubelet / cAdvisor                                       | yes   | CPU and memory per container (`container_cpu_usage_seconds_total`, `..._working_set_bytes`) |
| Alertmanager                                             | no    | no alerts in the MVP; saves RAM (its Grafana datasource is switched off too)                |
| node-exporter                                            | no    | host metrics are not part of the energy formula                                             |
| etcd, scheduler, controller-manager, kube-proxy scraping | no    | k3s does not expose them; the targets would be permanently down                             |
| API server and CoreDNS scraping                          | no    | not part of the energy formula                                                              |
| stock alert rules and stock dashboards                   | no    | they are for operating a cluster; our rules and dashboard are in the carbon-dashboard chart |

## Traces: Grafana Tempo (decision 049)

A second release, `tempo` (chart `grafana/tempo`, single binary, version `TEMPO_VERSION` in the
Makefile), settings in [`tempo-values.yaml`](tempo-values.yaml): platform node, 2Gi `local-path`
volume, 24 h retention, OTLP on `:4318` (HTTP) and `:4317` (gRPC), no usage report. Every Python
service sends its spans to `http://tempo.monitoring:4318` (`app/tracing.py`, the same file in each
service); Grafana has Tempo as a data source (`additionalDataSources` in `values.yaml`), so a
trace opens in **Explore → Tempo**, e.g. one QR check-in across the gateway, attendance-service
and auth-service.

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
`kube_node_labels{label_region}` is empty and the energy panels stay empty.

## What Prometheus scrapes

| Target                                                                                                                          | How                                                     |
| ------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------- |
| kubelet / cAdvisor, kube-state-metrics, Operator, Grafana                                                                       | built into the chart                                    |
| every service with `/metrics` (carbon-service, region-scheduler, demo, auth, people, schedule, curriculum, attendance, anomaly) | `ServiceMonitor` in its chart (`/metrics`, port `http`) |

- Each `ServiceMonitor` template is wrapped in
  `.Capabilities.APIVersions.Has "monitoring.coreos.com/v1/ServiceMonitor"`, so the charts
  still install and `helm lint` still passes where the Operator CRDs do not exist yet.
  **The object is only created when the CRDs exist at install time:** a service deployed
  before `make monitoring-up` must be deployed again to be scraped.
- Prometheus is set to select `ServiceMonitor`s from **all namespaces and without a
  release label** (`serviceMonitorSelectorNilUsesHelmValues: false`, and the same for
  PodMonitors, rules and probes). Our services live in `carbon-portal`, the stack in
  `monitoring`; without this setting Prometheus would ignore them.
- Scrape interval 30 s, set in `values.yaml`.

## Settings

| Setting                | Value                                                                                             | Why                                                                                                                                   |
| ---------------------- | ------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| Namespace              | `monitoring`                                                                                      | separate from the portal services in `carbon-portal`                                                                                  |
| Retention              | 3 days, at most 4 GB (`retentionSize`)                                                            | the demo needs hours, not weeks; the size cap keeps Prometheus below the 5Gi volume                                                   |
| Prometheus storage     | PersistentVolumeClaim `5Gi`, k3s `local-path` storage class                                       | metrics survive pod restarts, `helm upgrade` and `helm uninstall monitoring`; pinned to the platform node by the pod's `nodeSelector` |
| Grafana dashboards     | sidecar loads `ConfigMap`s labelled `grafana_dashboard: "1"` from every namespace                 | the carbon-dashboard chart ships the dashboard as a ConfigMap; the setting is the chart default, written down because it relies on it |
| Grafana URL            | `http://grafana.localhost:8080` (Traefik ingress of k3s, host port 8080 from `cluster.yaml`)      | no port-forward needed                                                                                                                |
| Grafana admin password | Kubernetes Secret `grafana-admin`, created by `make monitoring-up` with a random value if missing | CLAUDE.md rule 8: no secrets in the repo                                                                                              |
| Resources              | requests and limits set for every container (Prometheus limit 1Gi, Grafana 512Mi)                 | the whole stack stays under about 1 GB on a 16 GB laptop; the Grafana container alone measured about 250Mi                            |

Measured memory use (a few minutes after install): Prometheus ≈ 220 MB and growing with
retention, the Grafana pod ≈ 400 MB (Grafana 250 MB + two sidecars of 75 MB each),
Operator and kube-state-metrics ≈ 20 MB each → about 0.7–1 GB on top of the cluster's
1.1 GB.
Disk: at most 5 GB for the metrics volume (3 days of retention is far below that).

**What persists:** Prometheus data only. Grafana keeps nothing: its dashboards come from
`ConfigMap`s in the repo, so there is nothing to lose. The volume lives inside
the k3d node container, so `make down` deletes it with the cluster.

## Commands (Makefile)

| Command                                   | What it does                                                                                                                                                                           |
| ----------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `make monitoring-up`                      | add the Helm repos, create the namespace and the `grafana-admin` Secret if missing, `helm upgrade --install` with `values.yaml`, then Tempo with `tempo-values.yaml`, wait until ready |
| `helm uninstall monitoring -n monitoring` | uninstall the release; the namespace, the metrics volume and the Secret stay (CRDs stay)                                                                                               |
| `make passwords`                          | print the Grafana admin password from the Secret (and the portal's first admin)                                                                                                        |

## Files

```
deploy/monitoring/
  README.md     this file
  values.yaml   settings for kube-prometheus-stack (and the Tempo data source of Grafana)
  tempo-values.yaml  settings for Tempo (decision 049)
deploy/helm/<service>/templates/servicemonitor.yaml        one per service with /metrics
Makefile                                                   monitoring-up
```

## Tests

Automated, in [`deploy/tests/`](../tests/README.md) (pytest, run by CI). No cluster and no
internet: they run `helm template` on our own charts and read `values.yaml`.

| Test                     | Checks                                                                                                                |
| ------------------------ | --------------------------------------------------------------------------------------------------------------------- |
| ServiceMonitor guard     | without the Operator CRDs no `ServiceMonitor` is rendered; with them exactly one, matching the Service and its port   |
| placement (rules 4–6)    | a Deployment is either `carbon-aware` with no `affinity` / `nodeSelector`, or pinned to `role=platform`               |
| monitoring `values.yaml` | everything pinned to the platform node; node labels allowed for kube-state-metrics; Prometheus selects all namespaces |
| storage and secrets      | 5Gi volume, size cap below it, Grafana password only from a Secret (rule 8)                                           |

The cluster behaviour (targets up, queries, persistence) cannot run in CI. It is the
manual check below.

## Done when (tested locally before merge)

Start with `make cluster-up`, then `make monitoring-up`, then
`make deploy SERVICE=carbon-service` and `make deploy SERVICE=demo`. (If the services were
deployed first, deploy them again after `monitoring-up`: the `ServiceMonitor` objects are
only created once the Operator CRDs exist.)

1. All pods in `monitoring` are `Running` and on the `platform` node.
2. In Prometheus → Status → Targets, every target is **UP**: kubelet, cAdvisor,
   kube-state-metrics, `carbon-service`, `demo`.
3. These queries return data:
   - `region_carbon_gco2_kwh` → 3 series (`west`, `central`, `south`)
   - `kube_node_labels{label_region!=""}` → 3 series
   - `rate(container_cpu_usage_seconds_total{namespace="carbon-portal", pod=~"demo.*", container!=""}[2m])`
     → a few hundredths of a core per pod, up to 0.1 (the demo's `CPU_LOAD`); the
     `container!=""` filter drops the extra pod-level series cAdvisor also emits
   - `kube_pod_info{namespace="carbon-portal", pod=~"demo.*"}` → shows the node of each pod
4. `http://grafana.localhost:8080` opens; login works with `make passwords`.
5. `make deploy SERVICE=demo` a second time still works (the `ServiceMonitor` does not
   break the chart), and `kubectl get servicemonitor -A` lists `carbon-service` and `demo`.
6. **Persistence:** note a metric value from an hour ago, then delete the Prometheus pod
   (`kubectl -n monitoring delete pod prometheus-monitoring-kube-prometheus-prometheus-0`)
   and run `helm uninstall monitoring -n monitoring` + `make monitoring-up`. The same old value is still
   there, the PVC is `Bound`, and the volume is on the `platform` node.

## Trade-offs

- **The volume is local to one node** (`local-path`). If the platform node is lost, the
  history is lost with it; only `make down` or a lost node does that. A real cloud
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
