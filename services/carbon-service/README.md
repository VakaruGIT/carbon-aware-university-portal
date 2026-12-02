# carbon-service

Roadmap step 3. Decisions: [005 — Energy-Charts](../../docs/decisions/005-energy-charts-data-source.md),
[006 — score and anti-flapping](../../docs/decisions/006-region-score-anti-flapping.md).
Use case: UC1 in [use-cases.md](../../docs/use-cases.md).

Tells the platform **which region has the cleanest and cheapest electricity right now**.
It fetches live grid data for the 3 regions, computes carbon intensity and a score, and
serves the result over HTTP. The region-scheduler reads it; Prometheus scrapes it.

Runs on the platform node. Not carbon-aware itself (it is never moved).

**1 replica on purpose.** Values live in memory (a few numbers); after a restart the poller
refills them in about 2 minutes, and the scheduler makes no move while data is missing.
More replicas would each poll the API (rate limit) and need a shared cache — not worth it.

## Regions

| Region    | Grid    | `public_power?country=` | `price?bzn=` |
| --------- | ------- | ----------------------- | ------------ |
| `west`    | France  | `fr`                    | `FR`         |
| `central` | Germany | `de`                    | `DE-LU`      |
| `south`   | Spain   | `es`                    | `ES`         |

The mapping lives in config only (CLAUDE.md rule 7) — no country names in the logic.

## How it works

1. **Poll** Energy-Charts every 15 min per region: generation mix and day-ahead price.
   Calls are spread out (API limit about 2 requests/min per endpoint).
2. **Carbon:** `gCO2/kWh = Σ(MW_source × factor_source) / Σ(MW_source)`, using the latest
   time slot where every counted source has a value (a source with no data at all is
   skipped, so a provider gap cannot block a country). Factors: table in decision 005
   (`app/carbon.py`). Series without a factor are not counted: load, trading, storage
   consumption, battery, and Spain's small "Other renewables".
3. **Price:** the latest 15-min slot that is not in the future (the API also returns
   future slots).
4. **Score:** min-max normalise carbon and price across regions, then
   `score = 0.7 × carbon_norm + 0.3 × price_norm`. Lower is better.
5. **Fallback:** if a call fails (error, timeout, HTTP 429), keep the last good value and
   mark it `source: cache`. Data age keeps growing. After a `429` all calls pause until the
   `Retry-After` time.
6. **Override (demo):** forced values replace live data until cleared.
7. **Refresh now (decision 056):** `POST /refresh` wakes the poller for a new round at once
   (same order, pauses and `429` handling). No cooldown: one round at a time, as often as asked.

## API

| Method   | Path        | What it does                                        |
| -------- | ----------- | --------------------------------------------------- |
| `GET`    | `/regions`  | carbon, price, score, best region, data age, source |
| `POST`   | `/override` | force carbon/price per region (demo)                |
| `DELETE` | `/override` | clear the override, back to live data               |
| `POST`   | `/refresh`  | start a poll round now (`202`)                      |
| `GET`    | `/health`   | `{"status": "ok"}` — used by Kubernetes probes      |
| `GET`    | `/metrics`  | Prometheus metrics                                  |

`GET /regions` example:

```json
{
  "best_region": "west",
  "regions": [
    {
      "region": "west",
      "carbon_gco2_kwh": 45.2,
      "price_eur_mwh": 61.0,
      "score": 0.02,
      "source": "live",
      "data_age_seconds": 640
    },
    {
      "region": "central",
      "carbon_gco2_kwh": 380.5,
      "price_eur_mwh": 95.3,
      "score": 1.0,
      "source": "live",
      "data_age_seconds": 655
    },
    {
      "region": "south",
      "carbon_gco2_kwh": 108.0,
      "price_eur_mwh": 58.4,
      "score": 0.13,
      "source": "cache",
      "data_age_seconds": 2400
    }
  ],
  "attribution": "Data: Energy-Charts.info (Fraunhofer ISE), prices: Bundesnetzagentur | SMARD.de, CC BY 4.0"
}
```

- `source`: `live` (fresh), `cache` (last good value after a failure) or `override`.
- A region with no data yet is listed with `null` values and left out of the ranking.
- Score is rounded to 2 decimals in this example only.

`POST /override` body (any subset of regions):

```json
{
  "south": { "carbon_gco2_kwh": 20, "price_eur_mwh": 10 },
  "west": { "carbon_gco2_kwh": 500, "price_eur_mwh": 150 }
}
```

`POST /refresh` answers at once and does not wait for the data (a round takes about 80 s):
`202 {"refresh": "started"}`, `202 {"refresh": "running"}` when a round is running now, or `429`
with `Retry-After` only while calls are paused after Energy-Charts answered `429`.

The override and refresh have no login in Stage 1: the service is only reachable inside the cluster
(no Ingress). Auth comes with auth-service in Stage 2.

## Metrics

| Metric                         | Labels               | Meaning                 |
| ------------------------------ | -------------------- | ----------------------- |
| `region_carbon_gco2_kwh`       | `region`             | carbon intensity        |
| `region_price_eur_mwh`         | `region`             | electricity price       |
| `region_score`                 | `region`             | 0 = best, 1 = worst     |
| `region_data_age_seconds`      | `region`             | age of the value in use |
| `region_data_source`           | `region`, `source`   | 1 for the active source |
| `energy_charts_requests_total` | `endpoint`, `status` | API calls and outcome   |

## Configuration (environment variables)

| Variable                | Default                          | Meaning                                |
| ----------------------- | -------------------------------- | -------------------------------------- |
| `ENERGY_CHARTS_URL`     | `https://api.energy-charts.info` | API base URL                           |
| `POLL_INTERVAL_SECONDS` | `900`                            | how often each region is polled        |
| `POLL_STAGGER_SECONDS`  | `40`                             | pause between regions (API rate limit) |
| `CARBON_WEIGHT`         | `0.7`                            | score weight for carbon                |
| `PRICE_WEIGHT`          | `0.3`                            | score weight for price                 |
| `HTTP_TIMEOUT_SECONDS`  | `20`                             | timeout per API call                   |
| `PORT`                  | `8000`                           | HTTP port                              |
| `REGIONS_FILE`          | `regions.yaml`                   | region → country / price zone file     |

Region-to-country mapping is in `regions.yaml` (part of the service, overridable by a
ConfigMap later). No secrets: Energy-Charts needs no key.

## Code layout

```
services/carbon-service/
  pyproject.toml        uv project, ruff + pytest config
  uv.lock
  Dockerfile            python:3.12-slim, non-root
  regions.yaml          region → country / price zone
  app/
    main.py             FastAPI app and routes
    carbon.py           generation mix → gCO2/kWh   (pure function)
    scoring.py          normalisation + score       (pure function)
    energy_fetch.py     HTTP client for the Energy-Charts API
    store.py            latest values, cache, override, poller
    metrics.py          Prometheus metrics
    tracing.py          OpenTelemetry traces to Tempo (decision 049)
  tests/
```

## Vital tests

No internet, no cluster: HTTP is mocked.

| Test       | Checks                                                                                                                              |
| ---------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| carbon     | known generation mix → expected gCO2/kWh; non-generation series ignored, negative values count as 0                                 |
| scoring    | min-max + weights; all-equal values; region with missing data excluded                                                              |
| fallback   | API error / 429 → cached value served, `source: cache`, age grows                                                                   |
| override   | override beats live data; clearing returns to live                                                                                  |
| refresh    | `POST /refresh` starts a round, a press during a round starts none, a press after it starts the next; `429` only after an API `429` |
| price slot | future price slots are skipped                                                                                                      |

## Run locally

```sh
cd services/carbon-service
uv sync
uv run uvicorn app.main:app --reload --port 8000
uv run pytest
```

## Docker

Two-stage build: uv installs the locked dependencies, the final image has only Python,
the virtualenv and the app (about 240 MB), and runs as non-root user `10001`.

```sh
make dev        # from the repo root: build + run, then open http://localhost:8000/docs
```

Same as:

```sh
docker build -t carbon-service:dev services/carbon-service
docker run --rm -p 8000:8000 carbon-service:dev
```

Data: Energy-Charts.info (Fraunhofer ISE), prices: Bundesnetzagentur | SMARD.de, CC BY 4.0.
