# 050. Teachers write only the classes of their own courses; people, rooms and deletes are for admins

- Status: Accepted
- Date: 2026-12-01
- Changes the write rule of people-service and schedule-service from
  [decision 024](024-shared-jwt-check.md) ("teacher or admin writes") and
  [decision 032](032-schedule-on-courses.md). The rest of both stays.

## Context

schedule-service let every teacher create, change and delete any class and any room. The teacher
UI only offers the teacher's own courses (UC12), but the API did not check it, so one teacher could
move or delete the class of another, or delete a room. people-service had the same rule: any
teacher could create, change or delete students and teachers. Spec P1 and N15 say each role
changes only its own.

## Decision

| Route                                                             | Student | Teacher                          | Admin |
| ----------------------------------------------------------------- | ------- | -------------------------------- | ----- |
| `GET /rooms`, `GET /classes`                                      | yes     | yes                              | yes   |
| `POST /classes`                                                   | no      | only for a course they teach     | yes   |
| `PATCH /classes/{id}`                                             | no      | only a class of their own course | yes   |
| `DELETE /classes/{id}`                                            | no      | no                               | yes   |
| `POST`, `PATCH`, `DELETE /rooms`                                  | no      | no                               | yes   |
| people-service `POST`, `PATCH`, `DELETE` of students and teachers | no      | no                               | yes   |

- "Their own" = the course's teacher (copied into the class, decision 032) equals the `person_id`
  of the token. A teacher token without `person_id` owns nothing.
- Refused: `403 forbidden`, "You do not teach this course." For `POST` the course is looked up
  first, so an unknown course stays `422 unknown_course`.

## Why

- A teacher plans the weekly classes of their own courses; rooms are shared by the whole university,
  and deleting a class removes it from every enrolled student's week. Both are admin work.
- Who studies or teaches at the university is admin work too: no UI lets a teacher edit people, and
  the seed writes them with an admin login.
- The check is local: the teacher id is already in the class (decision 032) or comes with the
  course lookup that `POST` does anyway. No extra call.
- The same rule as attendance-service (decision 041): a teacher acts on their own classes, an admin
  on any.

## Trade-offs

- A teacher who wants a class removed asks an admin. The teacher UI has no delete button, so
  nothing in the UI changes.
- When a course gets a new teacher, the old classes keep the old teacher id until they are
  recreated (decision 032 already refuses a teacher change while a course has classes).
