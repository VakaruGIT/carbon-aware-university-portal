# carbon-dashboard (recording rules + Grafana dashboard)

Roadmap step 9. Features F7, F8 and requirement N2 in [spec.md](../../../docs/spec.md),
use case UC6 in [use-cases.md](../../../docs/use-cases.md). Decisions:
[008 — energy estimate](../../../docs/decisions/008-energy-estimation-not-kepler.md),
[006 — region score](../../../docs/decisions/006-region-score-anti-flapping.md),
[014 — monitoring stack](../../../docs/decisions/014-monitoring-stack.md).
Needs the monitoring stack of step 8 ([deploy/monitoring](../../monitoring/README.md)).

Turns the raw metrics already in Prometheus into the numbers the project is about, and shows
them: **which region is clean and cheap now, where each workload runs, and how much power
and CO2 it is estimated to cause.**

## What it is

A small Helm chart, installed into the `monitoring` namespace, with two objects:

| Object         | Name               | What it does                                                                                      |
| -------------- | ------------------ | ------------------------------------------------------------------------------------------------- |
| PrometheusRule | `carbon-portal`    | recording rules: power (W) and emissions (gCO2/h) per pod and per region                          |
| ConfigMap      | `carbon-dashboard` | the Grafana dashboard as JSON, label `grafana_dashboard: "1"` (loaded by the sidecar from step 8) |

Why a separate chart and not more settings in `deploy/monitoring/values.yaml`: it can be
installed, changed and removed without touching the monitoring stack, and the dashboard
JSON stays a real file instead of a string inside YAML. Like the `ServiceMonitor` of
step 8, the `PrometheusRule` is only rendered where the Operator CRDs exist, so
`helm lint` and `helm template` work without a cluster.

## Recording rules

Naming follows the Prometheus convention `level:metric`. The formula is decision 008; the
two coefficients are chart values (`wattsPerCore: 3.5`, `wattsPerGb: 0.392`) so the
numbers in the rules can be traced to the decision.

| Rule                             | Meaning                                     | Expression (short)                                                                                                                                                                                                                        |
| -------------------------------- | ------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `pod:power_watts`                | estimated power of a pod                    | `sum(rate(container_cpu_usage_seconds_total[2m])) × wattsPerCore + sum(container_memory_working_set_bytes) / 1e9 × wattsPerGb`, per `namespace, pod, node`, containers only (`container!=""`, no double counting of the pod-level series) |
| `pod:power_watts:region`         | the same, with the region of the pod's node | `pod:power_watts × on(node) group_left(label_region) kube_node_labels`, copied to a `region` label                                                                                                                                        |
| `region:power_watts`             | power per region                            | `sum by (region) (pod:power_watts:region)`                                                                                                                                                                                                |
| `pod:emissions_gco2_per_hour`    | estimated emissions of a pod                | `pod:power_watts:region / 1000 × region_carbon_gco2_kwh` of the pod's region                                                                                                                                                              |
| `region:emissions_gco2_per_hour` | emissions per region                        | `sum by (region) (pod:emissions_gco2_per_hour)`                                                                                                                                                                                           |

Checked against the live cluster before writing this page: the joins work with the labels
that step 8 produces (`node` on cAdvisor series, `label_region` on `kube_node_labels`).

Scope rules:

- A **workload** in the dashboard is a pod in the `carbon-portal` namespace. The regional
  totals include every pod running on a region node (for example the ingress pods of
  k3s), because that is real load on that region.
- **Platform pods have no region** (the platform node has `role=platform`, not `region=`).
  They get a power value but no emissions value, and are not counted in any region. This
  is intended: platform components never move (decision 007), so the region comparison
  does not apply to them.
- The numbers are **estimates, not measurements**, and are labelled so in the dashboard.
  The demo pods use about 0.4 W each, so the absolute gCO2/h values are tiny; what matters
  is the _difference between regions_ for the same load.

## Dashboard `Carbon-aware portal`

One dashboard `Carbon-aware portal`, fixed UID `carbon-portal`, data source Prometheus. Rows:

| Row         | Panels                                                                                                                                               | Answers                                   |
| ----------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------- |
| Grid        | carbon (gCO2/kWh) per region · price (EUR/MWh) per region · score per region · best region now · data age and source (`live` / `cache` / `override`) | where is it clean and cheap, is it fresh  |
| Placement   | pods per region over time (stacked) · table pod → node → region now                                                                                  | where do the workloads run, did they move |
| Energy      | power per region (W) · emissions per region (gCO2/h) · emissions per workload (gCO2/h) · total estimated gCO2/h                                      | what does it cost in CO2                  |
| Attribution | text panel                                                                                                                                           | licence and "estimated" notice            |

- The text panel contains, exactly: `Data: Energy-Charts.info (Fraunhofer ISE), prices:
Bundesnetzagentur | SMARD.de, CC BY 4.0` (CLAUDE.md rule 9) and the sentence
  "Energy and emissions are estimates (decision 008), not measurements."
- **Placement is derived from Kubernetes metrics** (`kube_pod_info` joined with
  `kube_node_labels`), not from the region-scheduler. So the dashboard works and shows moves
  made by hand today, and it needs no change when the scheduler arrives (step 6). The
  scheduler's own metrics (`scheduler_workload_region`, `scheduler_moves_total`,
  `scheduler_last_move_timestamp_seconds`, see decision 011 and the region-scheduler README)
  could get a panel now that its chart has a `ServiceMonitor` — a one-panel follow-up, not
  part of this step.
- The dashboard is code: it is changed in the repo (`files/carbon-portal.json`), not by hand
  in the Grafana UI (decision 014). To edit it visually: change it in Grafana, export the
  JSON, replace the file, commit.

**AI component row** (decision 042): the proof that the AI runs. Scans by trigger (green,
deadline, manual), the last scan, rows scored and students flagged, who wrote the reasons (LLM or
template), the carbon of the best region at the last scan with the 200 gCO2/kWh green line, and
scans per hour. A text panel says how to read it. A test checks that every `anomaly_*` metric of
the row exists in the anomaly-service code.

## Why

- **Why a separate chart, not more values in `deploy/monitoring/values.yaml`?** The stack
  of step 8 stays generic and changes rarely; rules and dashboard change often. Installing,
  changing or removing them must not touch Prometheus and Grafana. The dashboard JSON also
  stays a real file instead of a string inside YAML.
- **Why recording rules and not the long query in each panel?** The energy formula joins
  four metric sets. Written once as a rule it is testable (`promtool`), named
  (`pod:power_watts`), and cheap to read for every panel. Panels only add up rule results.
- **Why derive placement from Kubernetes metrics and not wait for the scheduler?** It is
  true whoever moved the pod (the scheduler, a hand-made patch, a rescheduled pod), it
  needs nothing from step 6, and it keeps the dashboard honest if the scheduler is wrong.
  The scheduler's metrics add the _reason_ later.
- **Why power-only for platform pods?** They never move (decision 007) and the platform
  node belongs to no region. Giving them a home region would invent a number; the region
  comparison is about what _can_ move.
- **Why test with `promtool` and not a Python copy of the formula?** A Python copy would
  test the copy. `promtool test rules` runs the real rendered rule expressions.
- **Why no Grafana folder?** Putting a dashboard into a folder needs extra Grafana sidecar
  settings in step 8's values; one dashboard in the default list is enough.

## Install

```sh
make dashboard-up      # helm upgrade --install carbon-dashboard, namespace monitoring
helm uninstall carbon-dashboard -n monitoring   # remove it
```

Requires `make monitoring-up` first. Open `http://grafana.localhost:8080` →
Dashboards → Carbon-aware portal.

## Files

```
deploy/helm/carbon-dashboard/
  Chart.yaml, values.yaml        wattsPerCore, wattsPerGb
  README.md                      this file
  templates/prometheusrule.yaml  recording rules (guarded by the CRD check)
  templates/dashboard.yaml       ConfigMap that holds the dashboard JSON
  files/carbon-portal.json       the dashboard
deploy/tests/test_dashboard.py   dashboard tests
deploy/tests/test_rules.py       rule tests (render + promtool)
deploy/tests/promtool/rules_test.yaml   fake series for promtool
Makefile                         dashboard-up / dashboard-down
```

## Tests

Automated, in [`deploy/tests/`](../../tests/README.md), run by the existing CI job. No
cluster and no internet.

| Test                 | Checks                                                                                                                        |
| -------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| rules guard          | no `PrometheusRule` without the CRDs; with them exactly one, with one rule group of 5 rules                                   |
| coefficients         | `3.5` and `0.392` in the rendered rules equal decision 008                                                                    |
| rule names           | unique; follow `level:metric`                                                                                                 |
| dashboard is valid   | JSON parses; panel ids and the dashboard UID are unique and fixed                                                             |
| attribution (rule 9) | the exact attribution line and the word "estimates" are in the dashboard                                                      |
| no dangling queries  | every metric used by a panel is either a rule defined in this chart or a known source metric (`region_*`, `kube_*`, cAdvisor) |
| rule math (promtool) | `promtool test rules` feeds fake CPU, memory, node-label and carbon series to the rendered rules and checks watts and gCO2/h  |

**Rule math.** The one calculation worth a real test is the energy formula itself, so it
runs under Prometheus' own unit-test tool, `promtool test rules`, with made-up series and no
cluster. Test case (`deploy/tests/promtool/rules_test.yaml`): a pod on a `west` node using
0.5 core and 2 GB → 0.5 × 3.5 + 2 × 0.392 = **2.534 W**; with 100 gCO2/kWh in `west` →
**0.2534 gCO2/h**. A second pod on the platform node has power but no region and no
emissions. `promtool` is not installed on our PCs: the test uses it from `PATH` if present,
else runs it from the pinned image `quay.io/prometheus/prometheus:v3.15.1` (same version as
the cluster) through Docker. Neither available → the test **fails** with a clear message,
it is never skipped.

## Done when (tested locally before merge)

With the stack of step 8, `carbon-service` and `demo` running:

1. `make dashboard-up` succeeds; `helm lint` passes.
2. Prometheus → Status → Rule health shows the group with 5 rules, all `ok`; each rule
   returns data (`region:power_watts` has `west`, `central` and `south` once pods run there).
3. Grafana lists the dashboard `Carbon-aware portal` without clicking anything;
   every panel has data, none says "No data" (the scheduler panel is not part of this step).
4. Numbers agree: `pod:emissions_gco2_per_hour` of a demo pod = `pod:power_watts` / 1000 ×
   the carbon intensity of its region (checked once by hand in Prometheus).
5. **Override test (F5):** `POST /override` on carbon-service with `south` very clean and the
   others dirty → the carbon and score panels change within one scrape; the best-region
   panel shows `south`; the source panel shows `override`; `DELETE /override` restores it.
6. **Placement test:** patch the `demo` Deployment to `south` by hand (the command in
   [services/demo/README.md](../../../services/demo/README.md)) → the "pods per region"
   panel shows the pods leave one region and appear in the other (a move is the step in the
   stacked chart; counting moves waits for the scheduler's counter, see above).
7. The attribution text is visible at the bottom of the dashboard.

## Trade-offs

- Estimated power and CO2, not measured (decision 008). Absolute values for the demo are
  tiny; the dashboard is for comparing regions, not for reporting real emissions.
- Platform pods are not attributed to a region (see scope rules).
- Placement comes from Kubernetes metrics, so it is accurate but does not show _why_ a move
  happened. The reason (scores, gap, minimum stay) arrives with the scheduler's metrics.
- The dashboard JSON is long and not meant to be read; reviewers should look at the
  rendered dashboard, and the tests guard the parts that matter (attribution, queries).

Data: Energy-Charts.info (Fraunhofer ISE), prices: Bundesnetzagentur | SMARD.de, CC BY 4.0.
