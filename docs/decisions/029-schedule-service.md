# 029. Rename class-service to schedule-service

- Status: Accepted
- Date: 2026-11-04
- Changes the name in [decision 021](021-class-service.md); its content (rooms, weekly classes,
  teacher check) stays.

## Context

class-service (decision 021) stores rooms and weekly classes. The next steps put more timetable
work into it: classes linked to course offerings, room and teacher overlap checks, and later a
**smart scheduling** feature that plans the timetable in green-energy windows. Programmes and
courses go to a separate curriculum-service. "class" then describes only one table of the
service; the job of the service is the **schedule**: where and when teaching happens.

Renaming later is more expensive than now: every new service, UI and test that calls it would
have to change again.

## Decision

**class-service becomes schedule-service. Behaviour stays exactly the same in this step**; only
names change.

| What                    | Before                         | After                             |
| ----------------------- | ------------------------------ | --------------------------------- |
| folder, image, chart    | `class-service`                | `schedule-service`                |
| Kubernetes Service name | `class-service:8000`           | `schedule-service:8000`           |
| PostgreSQL database     | `classes` (role `classes`)     | `schedule` (role `schedule`)      |
| Secret                  | `postgres-classes`             | `postgres-schedule`               |
| gateway route           | `/api/class/classes`, `/rooms` | `/api/schedule/classes`, `/rooms` |
| metrics prefix          | `class_…`                      | `schedule_…`                      |
| Python package name     | `class-service`                | `schedule-service`                |

- The REST paths inside the service stay `/rooms` and `/classes`: a class is still one weekly
  session. Only the gateway prefix and the host name change.
- `make up` creates the new database `schedule` (the postgres init Job runs on every upgrade).
  The old database `classes` is not migrated: it held demo and seed data only. A cluster from
  before this change is recreated: `make down && make up && make seed` (decision 030).
- Decision 021 keeps its status: its rules still hold under the new name. The decision index
  notes the rename.
- Owner: Dima does the rename (Andrei built class-service; he is told before the PR).

## Why

- **Name what it will be.** Smart scheduling, overlap checks and the timetable all belong to the
  schedule; a `class-service` that schedules would need explaining in every diagram.
- **Now, before the next services depend on it.** curriculum-service and the "My week" UIs will
  call it; renaming first keeps those steps free of a rename.
- **No data migration.** The database held only demo and seed rows, which decision 030
  recreates; copying them would be code for nothing.
- **Same paths inside.** `/classes` stays: a client sees `/api/schedule/classes`, which reads
  well, and the service code does not churn.

## Trade-offs

- A big mechanical change (folder, chart, CI, gateway, tests, docs, diagrams) in one step, with
  no new feature. Reviewed as "rename only".
- Every local cluster must be recreated once; the old `classes` database stays in a cluster that
  is only upgraded, unused.
- Old commits and decisions 021, 024, 025 still say "class-service"; they are history and are not
  rewritten.
