# Deployment tests

Roadmap step 8. Checks the Helm charts and `deploy/monitoring/values.yaml` against the
project rules in [CLAUDE.md](../../CLAUDE.md), so a broken chart fails in CI instead of in
the cluster. Same tools as the services: Python 3.12, uv, pytest, ruff.

No cluster. Needs the `helm` binary (CI installs it; locally see the
[root README](../../README.md#prerequisites)).

## What is tested

| File                        | Test                               | Rule it protects                                                                                 |
| --------------------------- | ---------------------------------- | ------------------------------------------------------------------------------------------------ |
| `test_charts.py`            | ServiceMonitor absent without CRDs | charts install before the monitoring stack exists                                                |
|                             | ServiceMonitor present with CRDs   | Prometheus can scrape the service: selector, port name `http`, `/metrics`                        |
|                             | placement of every Deployment      | rules 4–6: carbon-aware ones have no `affinity` / `nodeSelector`, others stay on `role=platform` |
| `test_monitoring_values.py` | everything on the platform node    | decision 007                                                                                     |
|                             | node labels exported               | `kube_node_labels{label_region}` exists (decision 008)                                           |
|                             | Prometheus selects all namespaces  | ServiceMonitors of `carbon-portal` are not ignored                                               |
|                             | storage and size cap               | decision 014: 5Gi volume, `retentionSize` below it                                               |
|                             | no password in the file            | rule 8: Grafana password only from a Secret                                                      |

Step 9 adds the energy rules and the dashboard ([carbon-dashboard](../helm/carbon-dashboard/README.md)):

| File                | Test                                  | What it protects                                                     |
| ------------------- | ------------------------------------- | -------------------------------------------------------------------- |
| `test_rules.py`     | no rules without CRDs; one group of 5 | the chart installs before the monitoring stack exists                |
|                     | names unique, `level:metric`          | Prometheus naming convention                                         |
|                     | coefficients equal decision 008       | `3.5` and `0.392` in the rules are the written-down ones             |
|                     | only known metrics                    | a typo in a metric name would silently produce no data               |
|                     | energy math with `promtool`           | fake CPU, memory, node labels and carbon in → right watts and gCO2/h |
| `test_dashboard.py` | unique ids, fixed UID                 | links and Makefile text rely on the UID                              |
|                     | attribution + "estimates" notice      | CLAUDE.md rule 9, decision 008                                       |
|                     | queries use only defined metrics      | every panel metric is a rule of the chart or a known source metric   |
|                     | Prometheus data source, ConfigMap     | the Grafana sidecar loads exactly the file in the repo               |

`promtool` is used from `PATH` if installed, otherwise from the Prometheus image
`quay.io/prometheus/prometheus:v3.15.1` (same version as the cluster) through Docker. With
neither, the test fails; it is never skipped. The first run pulls the image.

Step 13 adds PostgreSQL ([postgres](../helm/postgres/README.md)):

| File               | Test                                   | What it protects                                                         |
| ------------------ | -------------------------------------- | ------------------------------------------------------------------------ |
| `test_charts.py`   | placement covers StatefulSets and Jobs | stateful components stay on the platform node (decision 007)             |
| `test_postgres.py` | no password, one Secret per database   | rule 8; a service never sees another service's password                  |
|                    | init script is idempotent              | roles and databases are created only if missing; `PUBLIC` access revoked |
|                    | **real PostgreSQL in Docker**          | each role reaches only its own database; a changed password takes effect |
| `test_makefile.py` | database list, portable constructs     | `make` list equals the chart list; CLAUDE.md portability rule            |

The PostgreSQL tests start a throwaway container from the image tag in the chart, so they
need Docker (and pull the image once).

New chart = it is picked up automatically (the tests walk `deploy/helm/*`).

## Run

```sh
cd deploy/tests
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check .
```
