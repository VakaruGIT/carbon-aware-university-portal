# carbon-service Helm chart

Roadmap step 4. Decision: [004 — Helm](../../../docs/decisions/004-helm.md).
Service: [services/carbon-service](../../../services/carbon-service/README.md).

Runs carbon-service in the k3d cluster as **one pod on the platform node**, with a
stable in-cluster address that the region-scheduler (step 6) and Prometheus (step 8)
use.

## What gets deployed

| Kubernetes object | Name             | What it does                                                                                                                                   |
| ----------------- | ---------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| Namespace         | `carbon-portal`  | all our own services live here (created by `make deploy`)                                                                                      |
| Deployment        | `carbon-service` | runs 1 pod from the image, restarts it if it crashes                                                                                           |
| Service           | `carbon-service` | stable address `http://carbon-service.carbon-portal:8000` (in-cluster only)                                                                    |
| ServiceMonitor    | `carbon-service` | tells Prometheus to scrape `/metrics` (step 8); only created if the Prometheus Operator CRDs exist, so deploy again after `make monitoring-up` |

Not in this chart:

- **Ingress** — none. carbon-service is internal only, so the unauthenticated
  `/override` is not reachable from outside the cluster.
- **ConfigMap for `regions.yaml`** — the file is baked into the image. Add a ConfigMap
  only if regions must change without a rebuild.

## Placement and behaviour

| Setting         | Value                                                                                     | Why                                                          |
| --------------- | ----------------------------------------------------------------------------------------- | ------------------------------------------------------------ |
| `nodeSelector`  | `role=platform`                                                                           | platform components stay on server-0 and are never moved     |
| `carbon-aware`  | not set                                                                                   | the region-scheduler must not move this service (rule 6)     |
| `replicas`      | `1`                                                                                       | in-memory cache, one poller (see service README)             |
| update strategy | `RollingUpdate`, `maxUnavailable: 0`                                                      | new pod is Ready before the old one stops                    |
| readiness probe | `GET /health` every 10 s                                                                  | traffic only goes to a pod that answers                      |
| liveness probe  | `GET /health` every 20 s, 3 failures                                                      | a stuck pod is restarted                                     |
| resources       | requests `50m` CPU / `64Mi`, limit `256Mi`                                                | small; requests also feed the energy estimate (decision 008) |
| security        | non-root `10001`, read-only filesystem, no privilege escalation, all capabilities dropped | least privilege                                              |

## Values (`values.yaml`)

| Value                       | Default                        | Meaning                                                    |
| --------------------------- | ------------------------------ | ---------------------------------------------------------- |
| `image.repository`          | `carbon-service`               | local image; CD sets `ghcr.io/dumitrulunic/carbon-service` |
| `image.tag`                 | `dev`                          | CD sets the commit SHA                                     |
| `image.pullPolicy`          | `IfNotPresent`                 | use the image imported into k3d, do not pull               |
| `env.POLL_INTERVAL_SECONDS` | `900`                          | passed to the service as environment variables             |
| `env.POLL_STAGGER_SECONDS`  | `40`                           |                                                            |
| `env.CARBON_WEIGHT`         | `0.7`                          |                                                            |
| `env.PRICE_WEIGHT`          | `0.3`                          |                                                            |
| `port`                      | `8000`                         | container and Service port                                 |
| `nodeSelector`              | `role: platform`               | see above                                                  |
| `tracing.endpoint`          | `http://tempo.monitoring:4318` | OpenTelemetry traces to Tempo (decision 049); empty: off   |
| `resources`                 | see above                      |                                                            |

No secrets: Energy-Charts needs no key.

## Files

```
deploy/helm/carbon-service/
  Chart.yaml            chart name and version
  values.yaml           settings above
  templates/
    deployment.yaml
    service.yaml
    servicemonitor.yaml
```

## Commands (Makefile)

| Command                                          | What it does                                                               |
| ------------------------------------------------ | -------------------------------------------------------------------------- |
| `make deploy`                                    | build the image, `k3d image import` it, `helm upgrade --install` the chart |
| `helm uninstall carbon-service -n carbon-portal` | remove it                                                                  |

Prerequisites: a running cluster (`make cluster-up`), Docker, and **Helm**
(`winget install Helm.Helm` / `brew install helm`).

## Done when

- `make deploy` works on a fresh cluster.
- `kubectl -n carbon-portal get pods -o wide` shows 1 pod `Running` on
  `k3d-carbon-portal-server-0`.
- From inside the cluster, `http://carbon-service.carbon-portal:8000/regions` answers
  with live data.
- Running `make deploy` again after a code change rolls out the new pod with no
  downtime.
- `helm lint` passes; `deploy/tests` checks placement, security and the ServiceMonitor guard.
