# Deployment tests

Roadmap step 8. Checks the Helm charts and `deploy/monitoring/values.yaml` against the
project rules in [CLAUDE.md](../../CLAUDE.md), so a broken chart fails in CI instead of in
the cluster. Same tools as the services: Python 3.12, uv, pytest, ruff.

No cluster and no internet. Needs the `helm` binary (CI installs it; locally see the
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

New chart = it is picked up automatically (the tests walk `deploy/helm/*`).

## Run

```sh
cd deploy/tests
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check .
```
