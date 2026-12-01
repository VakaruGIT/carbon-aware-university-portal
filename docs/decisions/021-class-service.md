# 021. class-service: rooms and classes, teacher checked in people-service

- Status: Accepted; renamed by [029](029-schedule-service.md), login added by [024](024-shared-jwt-check.md), demo seed removed by [030](030-one-seed.md), teacher taken from the course and room and teacher overlaps refused by [032](032-schedule-on-courses.md)
- Date: 2026-10-27

## Context

Roadmap step 17, spec P3. The portal needs rooms and weekly classes (a class is held by one
teacher in one room on one weekday, between two times). people-service owns teachers and
auth-service owns logins; both exist. Decision 013 gives class-service its own database
`classes` (already created by the Postgres chart), decision 012 says services talk over
HTTP/REST, rule 2 forbids reading another service's tables. Still open: how `teacher_id` is
kept valid, whether the API needs a login now, and how strict the timetable rules are.

## Decision

**class-service is a JSON API** that follows decisions 017 (API conventions) and 018
(SQLAlchemy, Alembic, tests on a real PostgreSQL), with the same layout, chart and tests as
people-service.

- **Tables** in database `classes` (role `classes`):
  - `rooms`: `id`, `name` (unique, ignoring case), `building`, `capacity` (> 0), timestamps;
  - `classes`: `id`, `name`, `teacher_id`, `room_id` (foreign key to `rooms`), `weekday`
    (`Weekday` enum, `monday` … `sunday`), `start_time`, `end_time` (must be after
    `start_time`), timestamps.
- **`teacher_id` has no database foreign key** (it lives in another database). On
  `POST /classes` and on `PATCH /classes/{id}` when `teacher_id` changes, class-service calls
  `GET /teachers/{id}` on people-service. `404` there → `422 unknown_teacher`; people-service
  unreachable, slow (timeout 2 s) or answering anything except `200` / `404` → `503 service_unavailable`. Reading classes never calls
  people-service.
- **A room used by a class cannot be deleted**: `409 room_in_use`.
- **Same-room overlaps are not checked.** Building a timetable without clashes is the job of
  the later scheduling-service.
- **No login in this version.** The shared JWT check (`auth.py`, decision 019) does not
  exist yet. It is added to people-service and class-service together in one later step;
  until then class-service has no Ingress (in-cluster only), like people-service.
- **Placement:** stateless, `carbon-aware: "true"`, 2 replicas, migrations in a Helm hook Job
  (decision 018), config `PEOPLE_SERVICE_URL` (default `http://people-service:8000`).

## Why

- **Check the teacher over HTTP, not copy teachers into class-service.** A copy would need
  syncing and would break rule 2's "one owner per fact". One `GET` per write is cheap, and
  classes are written rarely.
- **Check on write only.** If reads called people-service, a people-service outage would take
  class lists down too. A teacher deleted later leaves a dangling id; the UIs show "unknown
  teacher" (the same trade-off people-service README already accepts).
- **`422` for an unknown teacher, `503` for an unreachable one.** The first is the client's
  mistake and retrying will not help; the second is ours and retrying may.
- **Rooms and classes in one service, not two.** A class cannot exist without a room and both
  are edited together by the same people; a second service would only add a network call.
- **No overlap check yet.** It needs rules about start and end times and room sharing that
  the scheduling-service will define anyway; doing it twice is waste.
- **No auth yet.** Blocking this step on `auth.py` would hold back the data model, API and
  chart, which do not depend on it.

## Trade-offs

- Anyone inside the cluster can write until `auth.py` lands.
- A class can point to a teacher deleted after the class was created.
- Two classes can use the same room at the same time.
- Creating a class fails while people-service is down (reads still work).
- Times have no time zone: they are local campus time, which is fine for one campus.
