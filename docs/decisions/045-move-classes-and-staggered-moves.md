# 045. Move classes and staggered moves

- Status: Accepted
- Date: 2026-11-28
- Changes [decision 006](006-region-score-anti-flapping.md) (one gap and one stay for all) and
  the "one global policy" trade-off of [decision 011](011-plain-scheduler-loop.md).

## Context

The region-scheduler moved every carbon-aware Deployment at once: one best region, one score
gap (0.15), one minimum stay (10 min) for all. So all services moved together in the same
round. That has three problems:

- Services differ. anomaly-service is batch work that nobody waits for; auth-service is on the
  path of every request, and every other service caches its public key.
- Ten rolling updates at once put all new pods on one node in the same minute, and every
  service fetches the key of auth-service while auth-service itself is rolling.
- Nothing checked that a move worked. With a broken target region every service would have
  been patched, and all new pods would have stayed Pending at once.

## Decision

1. **Move class per Deployment.** The chart sets the label `carbon-aware/class` next to
   `carbon-aware: "true"`. Three classes, relative to the global settings `MIN_SCORE_GAP` and
   `MIN_STAY_SECONDS`, so demo mode (60 s stay) shortens all of them:

   | Class      | Gap       | Minimum stay | Services                                             |
   | ---------- | --------- | ------------ | ---------------------------------------------------- |
   | `flexible` | gap × 0.5 | stay         | anomaly-service, demo                                |
   | `standard` | gap       | stay         | the UIs, people, curriculum, schedule (and no label) |
   | `careful`  | gap × 2   | stay × 3     | auth-service, attendance-service (mobile part)       |

2. **Staggered moves.** At most `MAX_MOVES_PER_ROUND` moves per round (default 2). Order:
   `flexible` first, then `standard`, then `careful`; in a class the largest gap first. A
   Deployment that must wait gets the reason "waiting: N moves this round" and moves in a later
   round. The services therefore follow a new best region in waves, batch work first and
   auth-service last.
3. **The next wave waits for the last one.** A round moves nothing while a carbon-aware
   Deployment is still rolling out (fewer updated or available replicas than wanted, or a spec
   the controller has not seen yet). The reason is "waiting: <name> is still rolling out". If
   the target region is broken, only the first wave hangs; the other services stay where they
   are, and the old pods keep serving (`maxUnavailable: 0`). The scheduler reads this from the
   Deployment status, so its RBAC stays the same: get, list and patch Deployments in its own
   namespace (spec N13).

The score, the best region and the attendance anchor (decision 037) stay as they are.

## Why

- Labels set by the charts keep rule 6: the scheduler still owns `nodeAffinity` alone, and a
  service's class is visible in its chart.
- Three fixed classes, not free numbers per Deployment: easy to explain and test; the class
  says why ("batch work may follow small wins", "the login service moves only for a clear win").
- Multiples of the global settings: one switch (demo mode) still speeds up every class.
- A move budget per round is the simplest stagger: no extra state. 10 Deployments in waves of 2,
  each wave after the last one is ready, take about 6 to 12 rounds of 60 s, inside one
  15-minute grid slot.
- Reading the Deployment status needs no new permission. A node check would need a
  ClusterRole, which no chart of this project may have.

## Trade-offs

- A full move takes several minutes instead of one round; the moved services work from
  different regions for that time. They all reach the database on the platform node anyway.
- A stuck rollout stops all later moves until it is fixed. That is on purpose (no blind moves,
  like N8), but it needs a person: `/status` and the scheduler log show the waiting reason.
- Classes are coarse. A per-service policy object (a CRD, decision 011) stays possible if three
  classes ever stop being enough.
