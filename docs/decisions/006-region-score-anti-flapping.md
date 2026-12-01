# 006. Region score and anti-flapping rules

- Status: Accepted; one gap and one stay for all are changed by [045](045-move-classes-and-staggered-moves.md) (move classes)
- Date: 2026-10-20

## Context

The scheduler must pick the "best" region from two signals with different units, and
must not move workloads back and forth on small changes (each move restarts pods and
costs energy itself).

## Decision

**Score** (lower is better), computed by the carbon-service:

```
carbon_norm = (carbon - min_carbon) / (max_carbon - min_carbon)   # 0..1 across regions
price_norm  = (price  - min_price)  / (max_price  - min_price)
score       = 0.7 * carbon_norm + 0.3 * price_norm
```

If all regions have the same value for a signal, its normalised value is 0 for all.
Regions with missing data are excluded from the ranking. Weights are configurable
(`CARBON_WEIGHT`, `PRICE_WEIGHT`). Negative prices (which happen) are handled
naturally by min-max normalisation.

**Anti-flapping**, applied by the region-scheduler:

1. Move only if the best region is clearly better: the score gap between the current
   region and the best region must be at least **0.15** (`MIN_SCORE_GAP`).
2. After a move, stay at least **10 minutes** (`MIN_STAY_SECONDS`; 60 s in demo mode).
3. Move with a rolling update (`maxUnavailable: 0`), so there is no downtime.

## Why

- 70/30: the project goal is sustainability first, cost second.
- Min-max normalisation makes the two units comparable and is easy to explain.
- The minimum gap and minimum stay time stop moves on noise; grid data only changes
  every 15 minutes anyway.

## Trade-offs

- Min-max is relative: the "worst" region always scores high even if all regions are
  green. Acceptable — moving to a greener region is still a gain. Revisit with
  absolute thresholds if moves happen between near-equal regions.
- Weights are a policy choice, not physics; documented and tunable.
