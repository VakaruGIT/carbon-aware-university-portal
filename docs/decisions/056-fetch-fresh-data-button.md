# 056. A "Fetch fresh data" button starts a poll round now

- Status: Accepted
- Date: 2026-12-02
- Amends [decision 005](005-energy-charts-data-source.md) (poll every 15 minutes) and
  [decision 016](016-showcase-ui.md) (showcase buttons).

## Context

carbon-service polls Energy-Charts every 15 minutes, one region after the other, 40 s apart
(decision 005: the API allows about 2 requests per minute per endpoint). A failed call keeps the
last good value. When a call fails and the region has no value yet (for example right after the
cluster starts, while the nodes are still restarting), the region shows "no data" for up to
15 minutes: it is grey on the map and left out of the ranking. The presenter can only wait, or
restart the carbon-service pod.

## Decision

1. carbon-service gets **`POST /refresh`**. It wakes the poller, which starts a new round at once:
   the same order of regions, the same 40 s pause between them, the same `429` handling. The
   15-minute timer then counts from this round.
2. The call **answers at once** and does not wait for the round (a round takes about 80 s):
   - `202` with `{"refresh": "started"}` when a round starts;
   - `202` with `{"refresh": "running"}` when a round is running now (no second round on top);
   - `429` with a `Retry-After` header only when Energy-Charts itself answered `429` and calls are
     paused.

   There is **no cooldown**: the presenter can press again as soon as a round has finished.

3. demo gets **`POST /api/refresh`**, which forwards to carbon-service `POST /refresh` and returns
   its answer (`502` when carbon-service cannot be reached).
4. The showcase page gets a **Fetch fresh data** button in the Regions panel. While a round runs
   it shows "fetching…"; the 3 s polling of `/api/showcase` shows each region turn
   `live` as its data arrives. After a `429` it shows "Energy-Charts asks to wait N s".
5. An active override still wins (decision 005). The button fetches live data under it; the page
   shows it once **Back to live** is pressed.

## Why

- One poller, one code path: the button reuses the round, the pauses and the `429` handling that
  are already tested. No second way to call Energy-Charts.
- No cooldown: the presenter decides when to fetch. Inside a round the 40 s pause still keeps the
  calls under the API limit, and only one round runs at a time.
- Answering at once keeps the page responsive; the page already polls, so it needs nothing new to
  show the result.

Alternatives:

- **Fetch all regions inside the request.** Simple to read, but the request takes about 80 s (or
  breaks the rate limit without the pauses).
- **Retry a region with no data sooner, without a button.** Fixes the start-up case on its own,
  but the presenter cannot ask for fresh data. It can still be added later; the two do not
  conflict.
- **A 2-minute cooldown between rounds.** Safer for the API limit, but the presenter wants to
  fetch again whenever a round has finished.
- **Restart the carbon-service pod.** Works today, but is not a button and loses the cache.

## Trade-offs

- `POST /refresh` has no login, like `/override`: carbon-service is reachable only inside the
  cluster, and demo's page only from the presenter's PC (decision 016).
- Pressing again right after each round can make Energy-Charts answer `429`. The service then
  pauses as the API asks (decision 005) and the button shows the wait.
- Fresh data is not instant: the last region arrives about 80 s after the press.
- Energy-Charts data lags about 2 hours behind real time (decision 005). Fetching more often does
  not make it newer; the button helps when a call failed, not to see the next minute.
