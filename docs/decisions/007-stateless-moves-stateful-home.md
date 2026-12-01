# 007. Only stateless services move; stateful stay home

- Status: Accepted; the critical-services part is superseded by [037](037-critical-anchor-deployment.md),
  then by [055](055-attendance-moves-without-anchor.md)
- Date: 2026-10-20

## Context

Moving a workload to a greener region saves carbon only if the move itself costs less
than it saves. Some services must also never be interrupted.

## Decision

- **Stateless services** (labeled `carbon-aware: "true"`) may be moved by the
  region-scheduler.
- **Stateful components** (databases, RabbitMQ, object storage) stay in a fixed
  **home region** and are never moved automatically.
- **Critical services** (attendance, alarm — later) are never scaled to zero or moved
  away completely: they keep at least 1 replica in their current region while extra
  replicas follow the green region.
- **Platform components** (Prometheus, Grafana, carbon-service, region-scheduler) run
  on the platform node and never move.

## Why

- Moving data means copying it across regions: network and storage energy, risk of
  data loss, consistency problems. For a small portal, the compute saved by moving a
  database is much smaller than the cost and risk of moving it.
- Stateless pods restart in seconds with no data, so moving them is cheap.
- Safety beats carbon: a fire alarm or a class check-in must work whatever the grid
  conditions are.

## Trade-offs

- Moved stateless services may talk to a database in another region (higher latency
  in a real cloud). Acceptable; revisit with read replicas if latency matters.
