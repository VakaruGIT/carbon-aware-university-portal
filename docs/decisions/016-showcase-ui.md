# 016. Showcase page in the demo service

- Status: Accepted
- Date: 2026-10-26

## Context

The presentation (roadmap step 12) has 5 minutes to show the core idea: workloads follow
clean and cheap electricity. `kubectl` output and Grafana graphs prove it, but they are hard
to follow for an audience. Live grid data also changes slowly (15-minute slots), so the
presenter needs buttons to trigger situations on demand (carbon-service override, UC4).

## Decision

Add one **showcase page** to the `demo` service: `http://demo.localhost:8080`.

- **Served by demo itself.** The page moves with the demo pods, so it can show "this page is
  served from south right now" (pod + node from the Downward API).
- **Real map:** [Leaflet](https://leafletjs.com) (pinned version, copied into the image, not
  loaded from a CDN) with **OpenStreetMap** tiles. Each region is a coloured circle at a
  fixed point in its country, coloured by score (green = best). Map points come from demo's
  config, not from service logic (CLAUDE.md rule 7).
- **Plain HTML + JS**, one static page, no build step, no Node in the image.
- **Backend endpoints in demo** (the browser cannot reach internal services):
  - `GET /api/showcase` — one JSON for the page, collected from
    carbon-service `/regions` (carbon, price, score, source per region),
    region-scheduler `/status` (current region, last decision and reason) and
    Prometheus (history).
  - `POST /api/scenario/{name}` — a button: sends a prepared override to carbon-service
    (`DELETE /override` for "back to live"). Scenario names are a `StrEnum`.
- **History from Prometheus:** a range query over `scheduler_workload_region{deployment="demo"}`
  for the last 6 hours; demo turns the series into a list of moves (time, from → to). Needs
  the monitoring stack (decision 014) and a ServiceMonitor for the region-scheduler (added
  in this step).
- **Refresh:** the page polls `/api/showcase` every 3 seconds.
- **Access:** Ingress `demo.localhost` on the k3s Traefik, host port bound to `127.0.0.1`
  (from step 8), so only the presenter's PC can open the page and press the buttons.

## Why

- Inside demo, not a new service: one page does not justify a new service, and a page that
  travels with the workload is the clearest possible proof of a move.
- Real map: recognisable at a glance in a presentation. Leaflet is small, stable and the
  standard for this; copying it into the image keeps the page working without a CDN.
- Plain HTML + JS instead of React: a single page with polling does not need components or a
  build; it keeps the Dockerfile unchanged.
- History from Prometheus instead of scheduler memory: survives scheduler restarts and uses
  data we already collect (no second history store).
- Buttons call carbon-service's existing override, so the scheduler, Kubernetes and the
  rolling update run exactly as with live data — only the input is changed (UC4).

## Trade-offs

- **Internet needed for map tiles** during the presentation. Without it the circles, numbers,
  history and buttons still work; only the background map is grey.
- OSM tile usage policy: light use only, attribution "© OpenStreetMap contributors" visible
  on the map (Leaflet shows it by default).
- **History needs the monitoring stack.** If Prometheus is down, the page shows "history not
  available" and everything else keeps working.
- History has no reason text (Prometheus stores numbers, not text); the reason of the
  latest decision comes from the scheduler's `/status`.
- demo, a stand-in workload, now calls carbon-service, the scheduler and Prometheus. Real
  portal services will not do this; the showcase code stays isolated in demo.
- **The buttons have no login.** Acceptable only because the Ingress is reachable from
  `127.0.0.1` alone; when auth-service exists (Stage 2), the scenario endpoint requires the
  `admin` role.
