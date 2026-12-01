# 036. Students read only their own records, enrolments and overview

- Status: Accepted
- Date: 2026-11-07
- Changes [decision 024](024-shared-jwt-check.md): "reads for any login" no longer holds for a
  student's personal data. Closes the privacy trade-off of [decision 035](035-student-pages.md).

## Context

Decision 024 lets every valid login read everything; it names the per-person rule as later work
("a student reads only their own record ... needs `person_id`"). Decision 035 repeats it as a
trade-off: the student UI asks only for the logged-in student's data, but the APIs answer any
login. Today a student can call `GET /api/people/students` and get the name and e-mail of all 300
students, or read another student's enrolments and overview by changing the id in the URL.

The access token already carries `person_id` (decision 019): for a student it is their id in
people-service. `auth.py` already returns it in `Principal`.

attendance-service (next on Andrei's list) needs the same check: a student checks in only as
themselves. Its `auth.py` will copy the helper this decision adds.

## Decision

### What counts as a student's own data

Data **about one student** is personal and is read only by that student, a teacher or an admin:

| Service            | Route                                                             | Personal |
| ------------------ | ----------------------------------------------------------------- | -------- |
| people-service     | `GET /students`, `GET /students/{id}`                             | yes      |
| curriculum-service | `GET /programme-enrolments`, `/programme-enrolments/{student_id}` | yes      |
| curriculum-service | `GET /course-enrolments`, `/course-enrolments/{id}`               | yes      |
| curriculum-service | `GET /students/{student_id}/overview`                             | yes      |
| people-service     | `GET /teachers`, `/teachers/{id}`                                 | no       |
| curriculum-service | programmes, subjects, semesters, courses                          | no       |
| schedule-service   | rooms, classes                                                    | no       |

Teachers, the catalogue, rooms and classes describe the university, not one student: the
student UI needs them for every student (teacher names, room names, subjects of the
programme), so they stay readable for any login. **schedule-service does not change.**

### The rule, for role `student` only

The token's `person_id` is the student's own id. `teacher` and `admin` read as before.

- **One record by id** (`/students/{id}`, `/programme-enrolments/{student_id}`,
  `/students/{student_id}/overview`): the id in the path must be the own id, else
  `403 forbidden`. Checked before the database is read, so the answer is the same whether the
  other record exists or not.
- **One course enrolment by id** (`/course-enrolments/{id}`): the row is read first (the path
  holds an enrolment id, not a student id); unknown id → `404`, another student's row → `403`.
- **Lists** (`/students`, `/programme-enrolments`, `/course-enrolments`): narrowed to the own
  rows, whatever filters are sent. A student asking `?student_id=<other>` gets an empty page,
  not an error. Paging and `total` count only the own rows.
- **A student token without `person_id`** (an account not linked to a person yet): every
  by-id read above gives `403`, every list is empty.

`403` uses the existing `forbidden` type and message of decision 024 ("Your role may not do
this."); no new error type.

### Where the code lives

`auth.py` of people-service and curriculum-service gets two small helpers next to
`require_role`, the same text in both copies:

- `check_own_student(user, student_id)` — raises `403` when the caller is a student and
  `student_id` is not their `person_id`; does nothing for teacher and admin.
- `own_student_filter(user)` — for a student, the id lists must be narrowed to (their
  `person_id`, or "no rows" when it is missing); for teacher and admin, no narrowing.

Each personal route calls one of them. The token is still checked only in `auth.py`.
schedule-service's copy of `auth.py` does not get them (no personal routes); the next service
with personal data copies them.

### Calls between services and the seed

- curriculum-service asks people-service `GET /students/{id}` only on admin writes (programme
  enrolment), with the admin's token: unchanged.
- schedule-service asks curriculum-service `GET /courses/{id}`: courses are not personal,
  unchanged.
- `make seed` logs in as admin: unchanged.
- The student UI already asks only for the own id (`person_id` from `/me`): unchanged.

### Tests (vital paths, security-relevant)

Per service, with tokens signed by the test key:

- a student reads their own record / programme enrolment / course enrolment / overview → `200`;
- the same routes with another student's id → `403`, also when that id does not exist;
- a student's list returns only their own rows, also with a filter for another student;
  `total` is the own count;
- a student token without `person_id` → `403` on by-id reads, empty lists;
- a teacher and an admin still read any student and full lists;
- teachers (people-service) and the catalogue (curriculum-service) stay readable for a student.

## Why

- **Per-route rule, not a new role or scope in the token.** The token already has `person_id`;
  a scope like `students:read:own` would change auth-service and every service for one check.
- **Narrow lists, `403` on single reads.** A list is a search: "my rows among all" has a clear,
  safe answer (only mine). A single read of another student is a request the caller may not make,
  so it gets the same `403` as a student write. Narrowing a single read into a `404` would hide
  the reason from a developer looking at a wrong id in the UI.
- **`403` before the database for ids in the path.** Same answer for an existing and an unknown
  id, so a student cannot probe which student ids exist.
- **Teachers and the catalogue stay open.** They are what a timetable shows; restricting them
  would break the student pages and protect no personal data of students.
- **Teachers keep reading every student.** A teacher of a course needs the students in it
  (attendance next). Narrowing teachers to "students in my courses" needs data from
  curriculum-service inside people-service; that is a later decision, made when attendance
  shows what teachers really read.
- **Helpers in `auth.py`, not a shared package.** Same reason as decision 024: a few lines,
  copied, tested in each service.

## Trade-offs

- Teachers still read the name and e-mail of every student, not only those in their courses.
- Student e-mails remain visible to teachers and admins, and teacher e-mails to everyone
  (staff directory). Accepted for a university portal.
- Two more helpers that can drift between the copies of `auth.py`; the tests of both services
  check the same cases.
- A student whose account is not linked to a person sees no personal data at all (empty pages,
  `403`), also on the student UI's own pages. That is an admin error to fix in auth-service, not
  here.
- A role change or a `person_id` change shows up in the next access token (at most 15 min,
  decision 019).
