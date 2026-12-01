# curriculum-service

Roadmap step 25. Decisions: [031 — curriculum-service](../../docs/decisions/031-curriculum-service.md),
[032 — schedule on courses](../../docs/decisions/032-schedule-on-courses.md),
[013 — database per service](../../docs/decisions/013-postgres-one-instance-db-per-service.md),
[017 — API conventions](../../docs/decisions/017-api-conventions.md),
[018 — SQLAlchemy, psycopg, Alembic](../../docs/decisions/018-data-access-sqlalchemy-alembic.md),
[024 — shared JWT check](../../docs/decisions/024-shared-jwt-check.md),
[030 — one seed](../../docs/decisions/030-one-seed.md).
Spec: P6, P7 in [spec.md](../../docs/spec.md). Use case: UC13 in [use-cases.md](../../docs/use-cases.md).

Stores **what is taught**: study programmes, their subjects with ECTS, calendar semesters,
courses (a subject taught in a semester by one teacher), which programme and semester number each
student is in, and which courses each student attends. schedule-service stores **when and where**
(rooms, weekly classes) and links each class to a course here.

| Word                | Example                                           |
| ------------------- | ------------------------------------------------- |
| programme           | BSc Computer Science (BCS), 6 semesters, 180 ECTS |
| subject             | BCS-1-03 Databases, 5 ECTS, semester number 1     |
| semester            | Winter 2026/27, 1 Oct 2026 – 31 Jan 2027          |
| course              | Databases (BCS) in Winter 2026/27, Dr. Tudor Dinu |
| programme enrolment | Ioana Moldovan → BCS, semester number 1           |
| course enrolment    | Ioana Moldovan → Databases (BCS), Winter 2026/27  |

> Status: done (steps 25, 27, 29, 30): the whole API (programmes, subjects, semesters, courses,
> programme and course enrolments, student overview), chart and gateway route.

Stateless, so it is **carbon-aware** and the region-scheduler moves it between regions; its data
lives in PostgreSQL on the platform node (database `curriculum`, role `curriculum`).

## API

Routes: `app/routes/` (one file per collection). Decision 017: JSON, `snake_case`, UUID ids, UTC timestamps, `problem+json` errors, `limit` /
`offset` lists. Through the gateway: `/api/curriculum/<collection>`.

| Method  | Path                                                          | What it does                                                                                                                                               | Who       |
| ------- | ------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- | --------- |
| `GET`   | `/programmes`, `/programmes/{id}`                             | list (`?degree=`), read                                                                                                                                    | any login |
| `POST`  | `/programmes`                                                 | create                                                                                                                                                     | admin     |
| `GET`   | `/subjects`, `/subjects/{id}`                                 | list (`?programme_id=`, `?semester_number=`), read                                                                                                         | any login |
| `POST`  | `/subjects`                                                   | create                                                                                                                                                     | admin     |
| `GET`   | `/semesters`, `/semesters/{id}`                               | list, read                                                                                                                                                 | any login |
| `POST`  | `/semesters`                                                  | create                                                                                                                                                     | admin     |
| `GET`   | `/courses`, `/courses/{id}`                                   | list (`?semester_id=`, `?teacher_id=`, `?subject_id=`), read                                                                                               | any login |
| `POST`  | `/courses`                                                    | create (teacher checked in people-service)                                                                                                                 | admin     |
| `PATCH` | `/courses/{id}`                                               | change `teacher_id` (`409` while the course has classes)                                                                                                   | admin     |
| `GET`   | `/programme-enrolments`, `/programme-enrolments/{student_id}` | list (`?programme_id=`, `?semester_number=`), read                                                                                                         | own data  |
| `POST`  | `/programme-enrolments`                                       | put a student into a programme and semester number                                                                                                         | admin     |
| `PATCH` | `/programme-enrolments/{student_id}`                          | change the semester number (or programme)                                                                                                                  | admin     |
| `GET`   | `/course-enrolments`, `/course-enrolments/{id}`               | list (`?course_id=`, `?student_id=`), read                                                                                                                 | own data  |
| `GET`   | `/students/{student_id}/overview`                             | programme, semester number, current semester, its courses with subject and `teacher_id` (decision 035); `?semester_id=`; `404` without programme enrolment | own data  |
| `POST`  | `/course-enrolments`                                          | enrol a student in a course (strict rule below)                                                                                                            | admin     |
| `GET`   | `/health`, `/ready`, `/metrics`                               | liveness, database check, Prometheus                                                                                                                       | —         |

**Own data** (Who column, [decision 036](../../docs/decisions/036-students-read-own-data.md)). For
role `student` (the token's `person_id` is the own id): a programme enrolment or overview of
another student → `403`, checked before the database is read; a course enrolment of another
student → `403` (unknown id → `404`); lists of programme and course enrolments hold only the own
rows, whatever filters are sent. A student token without `person_id` gets `403` on single
reads and empty lists.
Programmes, subjects, semesters and courses stay readable for any login. Helpers
`check_own_student` and `own_student_filter` in `app/auth.py`.

Not yet: deleting course enrolments, enrolment by the course's teacher, self-enrolment, capacity;
a programme change keeps the course enrolments made before it.

### Course enrolment rule

`POST /course-enrolments` `{"student_id": …, "course_id": …}` is accepted only if the student has
a programme enrolment, the course's subject is in the student's programme, and the subject's
semester number is the student's current one. All checks are local (one database, no call to
another service): the student was checked in people-service when the programme enrolment was made.

| Case                                  | Status | `type`                   |
| ------------------------------------- | ------ | ------------------------ |
| student has no programme enrolment    | `422`  | `no_programme_enrolment` |
| subject belongs to another programme  | `422`  | `not_in_programme`       |
| subject is in another semester number | `422`  | `wrong_semester_number`  |
| unknown course                        | `422`  | `unknown_course`         |
| already enrolled                      | `409`  | `already_enrolled`       |

### Other errors (examples)

| Case                                                      | Status | `type`                                 |
| --------------------------------------------------------- | ------ | -------------------------------------- |
| programme or subject code, or semester name, already used | `409`  | `code_taken` / `name_taken`            |
| subject for a programme that does not exist               | `422`  | `unknown_programme`                    |
| course for a subject or semester that does not exist      | `422`  | `unknown_subject` / `unknown_semester` |
| second course of a subject in the same semester           | `409`  | `course_exists`                        |
| second programme enrolment of a student                   | `409`  | `already_in_programme`                 |
| teacher or student not found in people-service            | `422`  | `unknown_teacher` / `unknown_student`  |
| semester number outside `1 … programme.semesters`         | `422`  | `validation_error`                     |
| teacher change while schedule-service has classes for it  | `409`  | `course_has_classes`                   |
| people-service or schedule-service unreachable (writes)   | `503`  | `service_unavailable`                  |

Login: `auth.py`, the same file as in people-service and schedule-service (decision 024): no or
bad token `401`, wrong role `403`; every write needs the role `admin` (`ADMINS`).

Calls to other services: `app/clients.py`. Only writes call them, with the caller's token, and
before the database is touched, so no connection is held while we wait. A `401` from them is passed on;
any other failure (timeout, `5xx`, another status) gives `503`, nothing is stored.

### Why a teacher change asks schedule-service

schedule-service copies the teacher of a course into each of its weekly classes, to find teacher
overlaps without asking us for every class (decision 032). If the teacher changed here while
classes exist, those copies would be wrong. So `PATCH /courses/{id}` asks
`GET /classes?course_id=…&limit=1` and answers `409 course_has_classes` while one exists.

Only classes whose `course_id` matches count. A schedule-service from before step 26 ignores the
filter and returns classes without `course_id`; they must not block every teacher change.

## Data

Database `curriculum`, six tables (decision 031). Rules that fit one row are enforced by the
database too, so a script or a psql session cannot break them; rules that need another table are
checked by the API.

| Table                  | Key points                                                                                                 |
| ---------------------- | ---------------------------------------------------------------------------------------------------------- |
| `programmes`           | `code` unique ignoring case; `degree` `bachelor` \| `master` (`CHECK`); 1–12 `semesters`; `ects_total > 0` |
| `subjects`             | FK → programme; `code` unique ignoring case; `ects` 1–30; `semester_number ≥ 1` (≤ programme: API)         |
| `semesters`            | `name` unique ignoring case; `end_date > start_date`                                                       |
| `courses`              | FK → subject, FK → semester; unique `(subject_id, semester_id)`; `teacher_id` without FK                   |
| `programme_enrolments` | `student_id` primary key (one programme per student); FK → programme; `semester_number ≥ 1`                |
| `course_enrolments`    | FK → course; unique `(student_id, course_id)`                                                              |

`teacher_id` and `student_id` are people-service ids; no foreign key across databases (rule 2).
Foreign keys are `ON DELETE RESTRICT`: a programme with subjects (and so on down) cannot be
deleted by accident. `degree` is the `StrEnum` `Degree`.

## Configuration

| Variable                                             | Default                        | Meaning                                              |
| ---------------------------------------------------- | ------------------------------ | ---------------------------------------------------- |
| `DATABASE_URL`                                       | —                              | built by the chart from Secret `postgres-curriculum` |
| `PEOPLE_SERVICE_URL`                                 | `http://people-service:8000`   | teacher and student checks                           |
| `SCHEDULE_SERVICE_URL`                               | `http://schedule-service:8000` | "has this course classes?" before a teacher change   |
| `AUTH_SERVICE_URL`                                   | `http://auth-service:8000`     | public key for the token check                       |
| `PEOPLE_TIMEOUT`, `SCHEDULE_TIMEOUT`, `AUTH_TIMEOUT` | `2`                            | seconds before `503`                                 |

## Metrics

| Metric                      | Labels                      | Meaning                                                                                     |
| --------------------------- | --------------------------- | ------------------------------------------------------------------------------------------- |
| `curriculum_requests_total` | `method`, `route`, `status` | requests served; `route` is the pattern (unknown paths count as `other`), never the real id |
| `curriculum_up`             | —                           | `1` when the last database check worked                                                     |

## Test data

None in the service (decision 030). `make seed` creates 10 programmes, 300 subjects, the semester
`Winter 2026/27`, 60 courses, 300 programme enrolments and 1 800 course enrolments through this API.

## Tests

`uv run pytest` in this folder (needs Docker: a throwaway PostgreSQL, as in the other services).

| Test                  | Checks                                                                                                                                                                                                                                         | Status |
| --------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------ |
| service               | `/health` without the database, `/ready` `200` / `503`, metrics by route pattern, `404` as problem+json                                                                                                                                        | done   |
| migrations            | upgrade creates the six tables, downgrade removes them; models and migration describe the same schema                                                                                                                                          | done   |
| database rules        | codes and semester names unique ignoring case; one course per subject and semester; one enrolment per pair; wrong degree and backwards dates refused; programme with subjects not deletable                                                    | done   |
| course enrolment rule | accepted for same programme and current semester number; the four refusals above, nothing stored; `already_enrolled`; next semester number opens its courses; no other service asked                                                           | done   |
| teacher change        | `409` while schedule-service reports classes; allowed when none; old classes without `course_id` do not block; schedule-service down → `503`                                                                                                   | done   |
| people checks         | unknown teacher / student → `422`; people-service down or `500` → `503` and nothing stored; caller's token forwarded                                                                                                                           | done   |
| courses API           | create, read, filter by teacher and semester; `course_exists`; `unknown_subject` / `unknown_semester`; unknown course on `PATCH` → `404`                                                                                                       | done   |
| catalogue API         | programmes, subjects, semesters: create and read; filters and paging; `409` for a used code or name ignoring case; `unknown_programme`; impossible values `422`                                                                                | done   |
| semester bounds       | subject and programme enrolment semester number outside the programme → `422`, also on `PATCH`                                                                                                                                                 | done   |
| student overview      | own courses of the current semester with subjects; current-semester rule (first and last day, between, after, before all); `?semester_id=`, unknown → `422`; no programme enrolment → `404`; no semester → `null`; own/staff, no token → `401` | done   |
| roles                 | student and teacher writes → `403`, reads for any login, no token → `401`                                                                                                                                                                      | done   |
| own data              | student: own programme enrolment, course enrolment, overview `200`; another student's `403` (also unknown ids); lists only own rows, also with `?student_id=<other>`; no `person_id` → `403` / empty; teacher, admin read all                  | done   |
| chart                 | carbon-aware without placement fields, migration Job on the platform node, only `postgres-curriculum` read                                                                                                                                     | done   |

## Done when (tested locally before merge)

1. `make up`: 2 pods `Ready`, migration Job completed; `make seed` fills programmes to course
   enrolments.
2. Through the gateway: an admin enrols a student in a course of their programme and semester
   number; another programme's course gives `422 not_in_programme`.
3. Region move with the region-scheduler: 0 failed requests.
4. All tests pass; `ruff`, `prettier`, `helm lint` clean; checked on Linux, macOS and Windows.
