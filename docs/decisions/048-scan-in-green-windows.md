# 048. The AI scan follows green windows, day and night

- Status: Accepted
- Date: 2026-11-28
- Changes the night window of [decision 042](042-anomaly-service.md) (section 2, "One scan per night"); the rest
  of 042 stays.

## Context

Decision 042 ran the scan once a night, at the first green moment between 22:00 and 06:00, or at
05:00. So the only carbon-aware batch work of the portal was bound to the clock first and to the
grid second:

- Clean power is not a night thing. In the south region solar makes midday the cleanest time; at
  night the grid often burns more gas.
- A teacher sees warnings that are up to a day old, even on days with plenty of clean power.

## Decision

1. **Periods instead of a night.** The day is split into periods of `SCAN_EVERY_HOURS` (default
   6, so 00–06, 06–12, 12–18 and 18–24 UTC). Each period gets **at most one** automatic scan.
2. **Green first.** Inside a period the loop scans as soon as the best region is at or below
   `GREEN_THRESHOLD` (trigger `green`). A period without clean power gets no scan.
3. **At least one a day.** When the last automatic scan is `MAX_HOURS_WITHOUT_SCAN` (default 24)
   ago, the loop scans anyway (trigger `deadline`). carbon-service down counts as not green, so
   this deadline still comes. The fixed 05:00 deadline of decision 042 is gone.
4. A manual scan (`POST /runs`) counts for neither rule. The advisory lock and the
   check under the lock keep one scan per period with several replicas.

## Why

- The scan runs when power is clean, whenever that is: up to four times on a clean day, once on a
  dirty one. That is time-shifting driven by the grid, not by the clock.
- Fresher warnings on clean days at no extra carbon cost: a scan is a few seconds of CPU
  (decision 047 measures it).
- Fixed periods and one maximum gap keep the rule easy to explain and to test: never two
  automatic scans in one period, never more than 24 h without one.

## Trade-offs

- Up to four scans a day instead of one: more Groq calls (still far below the free tier) and more
  runs in the database.
- A warning can appear and disappear between two scans of one day when a student's attendance
  changes; the teacher sees the latest scan.
- `GREEN_THRESHOLD` stays absolute (200 gCO2/kWh). A grid that is always below it scans at the
  start of every period; the deadline rule then never fires.
