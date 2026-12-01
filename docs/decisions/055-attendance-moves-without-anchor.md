# 055. attendance-service moves like the other services, without an anchor

- Status: Accepted
- Date: 2026-12-01
- Supersedes [decision 037](037-critical-anchor-deployment.md) (the pinned anchor) and the
  critical-services part of [decision 007](007-stateless-moves-stateful-home.md); changes CLAUDE.md
  rule 4 and spec N4.

## Context

attendance-service runs as two Deployments: two replicas that follow the best region, and one
anchor replica pinned to `central` (decision 037). The anchor is hard to explain, and it protects
less than it seems to:

- When the best region is `central`, all three replicas run on the same node.
- auth-service has no anchor. A new login, a token refresh and the first key fetch of a new pod all
  need it, so an attendance anchor alone does not keep check-in working.
- A single PostgreSQL is behind every replica.

## Decision

1. attendance-service is **one carbon-aware Deployment with 2 replicas**. The anchor Deployment and
   the value `anchor.region` are removed.
2. It stays in class `careful` (decision 045), like auth-service: it moves last, only for a clear
   win, and stays three times as long.
3. Kept: `maxUnavailable: 0` with `maxSurge: 1`, the readiness probe, the `preStop` pause and the
   PodDisruptionBudget with `minAvailable: 1`.
4. The Deployment keeps its selector, with the `component: mobile` label. A selector cannot be
   changed on an existing Deployment, so renaming it would mean deleting and recreating it.
5. The region-scheduler does not change.
6. Rule 4 and N4 become: "Critical services are never scaled down for carbon. They may move, but
   only with a rolling update that keeps replicas ready all the time." alarm-service, when it is
   built, follows the same rule.

## Why

- One rule for all services, explained in one sentence: everything stateless follows clean power.
- Attendance and login are treated the same, which the anchor did not do.
- An ordinary move does not need the anchor: a new pod is ready before an old one stops.

Alternatives:

- **Keep the anchor (037), and add one for auth-service.** Safest for one failing region while the
  moving replicas are elsewhere, but two more concepts to explain and test.
- **Critical services do not move and run one replica per region.** The best availability of the
  three and also easy to explain, but these services then save no carbon.

## Trade-offs

- **Availability goes down.** Both replicas run in one region. If its node fails, check-in is down
  until the node returns or the scheduler moves the Deployment: the region pin is a hard rule, so
  Kubernetes cannot start the pods elsewhere. The scheduler chooses by score, not by node health,
  so it may not move them. Today the anchor covers this when the replicas are not in `central`.
- The "critical service that is also carbon-aware, with a guaranteed copy" point of the
  presentation is lost.
- If check-in must survive the loss of a region, use the one-replica-per-region alternative.
