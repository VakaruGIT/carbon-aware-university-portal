# 031. curriculum-service: programmes, subjects, semesters, courses, enrolments

- Status: Accepted
- Date: 2026-11-04
- Names changed before merge (same day): term → semester, offering → course, the old course →
  subject, membership → programme enrolment, enrolment → course enrolment.

## Context

The portal knows people (people-service), logins (auth-service) and a weekly timetable of rooms
and classes (schedule-service, decision 029). It does not know **what** is taught: there are no
study programmes, no subjects with ECTS, no semesters and no link between a student and a class.
The next features need exactly that: a student's week, a teacher's courses, attendance per
enrolled student (later), and a smart scheduler that plans courses into rooms (later).

Agreed with the team (grilling session, 2026-11-03):

- 5 bachelor and 5 master programmes, full curricula with ECTS;
- every programme has its **own copy** of a subject (the material can differ), even when the same
  teacher teaches it in two programmes;
- both a **semester number** (position in the programme, 1…6) and a **calendar semester**
  (Winter 2026/27);
- a student belongs to exactly one programme; enrolment is strict and done by an admin for now.

Options for where this lives: extend schedule-service, rename it to an "academic" service, or a
new service. Rule 2 (each service owns its data) and the enrolment check decide it.

## Decision

**A new service, `curriculum-service`, owns programmes, subjects, semesters, courses, programme
enrolments and course enrolments** in its own database `curriculum`. schedule-service keeps rooms
and the weekly timetable and links each class to a course (decision 032).

### Words

| Word                    | Means                                                            | Example                                           |
| ----------------------- | ---------------------------------------------------------------- | ------------------------------------------------- |
| **programme**           | a study programme                                                | BSc Computer Science (BCS), 6 semesters, 180 ECTS |
| **subject**             | a programme's curriculum entry with ECTS, in one semester number | BCS-1-03 Databases, 5 ECTS, semester number 1     |
| **semester**            | a calendar period                                                | Winter 2026/27, 1 Oct 2026 – 31 Jan 2027          |
| **semester number**     | the position inside a programme                                  | 1 … 6 (bachelor), 1 … 4 (master)                  |
| **course**              | one subject taught in one semester by one teacher                | Databases (BCS) in Winter 2026/27, Dr. Tudor Dinu |
| **programme enrolment** | a student's programme and current semester number                | Ioana Moldovan → BCS, semester number 1           |
| **course enrolment**    | a student attending a course                                     | Ioana Moldovan → Databases (BCS), Winter 2026/27  |

### Data

| Entity                  | Fields                                                                                     | Rules                                                                                           |
| ----------------------- | ------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------- |
| **programme**           | `id`, `code` (`BCS`), `name`, `degree` (`bachelor` \| `master`), `semesters`, `ects_total` | bachelor: 6 semesters, 180 ECTS; master: 4 semesters, 120 ECTS; code unique                     |
| **subject**             | `id`, `code` (`BCS-1-03`), `name`, `ects`, `programme_id`, `semester_number`               | belongs to one programme (own copy); `1 ≤ semester_number ≤ programme.semesters`; all mandatory |
| **semester**            | `id`, `name` (`Winter 2026/27`), `start_date`, `end_date`                                  | `end_date > start_date`; name unique; no "current" flag (UIs pick by date later)                |
| **course**              | `id`, `subject_id`, `semester_id`, `teacher_id`                                            | one per subject per semester (unique); exactly one teacher, checked in people-service           |
| **programme enrolment** | `student_id` (key), `programme_id`, `semester_number`                                      | one per student; student checked in people-service; `1 ≤ semester_number ≤ programme.semesters` |
| **course enrolment**    | `id`, `student_id`, `course_id`                                                            | unique pair; allowed only by the enrolment rule below                                           |

`degree` is a `StrEnum` (`Degree.BACHELOR`, `Degree.MASTER`). `teacher_id` and `student_id` are
people-service ids without a foreign key (other database, as in decision 021).

### Course enrolment rule (strict)

`POST /course-enrolments` with `student_id` and `course_id` succeeds only if:

1. the student has a programme enrolment (`422 no_programme_enrolment` otherwise);
2. the course's subject belongs to the student's programme (`422 not_in_programme`);
3. the subject's semester number is the student's **current** one (`422 wrong_semester_number`).

No later subjects, no retakes. A second enrolment in the same course is `409 already_enrolled`.
Changing a student's programme or semester number leaves existing course enrolments alone.

### API (decision 017 conventions)

| Path                                                          | Calls                                                                                    | Who writes |
| ------------------------------------------------------------- | ---------------------------------------------------------------------------------------- | ---------- |
| `/programmes`, `/programmes/{id}`                             | list, create, read                                                                       | admin      |
| `/subjects`, `/subjects/{id}`                                 | list (`?programme_id=`, `?semester_number=`), create, read                               | admin      |
| `/semesters`, `/semesters/{id}`                               | list, create, read                                                                       | admin      |
| `/courses`, `/courses/{id}`                                   | list (`?semester_id=`, `?teacher_id=`, `?subject_id=`), create, read, `PATCH teacher_id` | admin      |
| `/programme-enrolments`, `/programme-enrolments/{student_id}` | list (`?programme_id=`), create, read, `PATCH semester_number` (or programme)            | admin      |
| `/course-enrolments`, `/course-enrolments/{id}`               | list (`?course_id=`, `?student_id=`), create, read                                       | admin      |
| `/health`, `/ready`, `/metrics`                               | as every service                                                                         | —          |

- **Reads:** any login. **Writes:** admin only (decision 024 check, `auth.py`).
- **Not now:** deleting course enrolments, enrolment by the course's teacher, self-enrolment,
  capacity. Each comes later with its own step.
- **Teacher change of a course:** refused with `409 course_has_classes` while schedule-service
  has classes for it (curriculum-service asks `GET /classes?course_id=…&limit=1` with the
  caller's token; schedule-service down → `503`).
- **Gateway** (decision 025): `/api/curriculum/<collection>` for the six collections above, prefix
  stripped; `/health`, `/ready`, `/metrics`, `/docs` stay inside the cluster.

### Service

Same pattern as people-service and schedule-service: FastAPI, SQLAlchemy 2 + Alembic (decision
018), database `curriculum` in the shared PostgreSQL (decision 013), `auth.py` copied (decision
024), stateless and **carbon-aware**, 2 replicas, no `affinity`, `/health` + `/ready` + `/metrics`,
own chart, CI through the existing workflow, `make up` deploys it. No demo seed in the service
(decision 030).

### Test data (`make seed`, decision 030)

| Data                 | Amount | Rule                                                                                                                                                                                                                                                                     |
| -------------------- | -----: | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| programmes           |     10 | BSc: Computer Science (BCS), Data Science & AI (BDS), Business Informatics (BBI), Electrical Engineering (BEE), Physics (BPH); MSc: Cloud Computing (MCC), Artificial Intelligence (MAI), Cyber Security (MCS), Sustainable Energy Systems (MSE), Data Engineering (MDE) |
| subjects             |    300 | full curricula, 5 ECTS each, 6 per semester number; semester-1 names hand-written, later ones from a subject pool per programme                                                                                                                                          |
| semesters            |      1 | `Winter 2026/27`, 2026-10-01 – 2027-01-31                                                                                                                                                                                                                                |
| courses              |     60 | the semester-number-1 subjects of all programmes in Winter 2026/27                                                                                                                                                                                                       |
| teachers             |     30 | per department; 10 teach 1 course, 10 teach 2, 10 teach 3; the same subject name in different programmes gets the same teacher                                                                                                                                           |
| programme enrolments |    300 | 40 per bachelor, 20 per master programme, all in semester number 1                                                                                                                                                                                                       |
| course enrolments    |  1 800 | every student in the 6 courses of their programme's semester number 1                                                                                                                                                                                                    |

The seed teachers' departments change to fit the programmes (e.g. Electrical Engineering instead
of Languages).

## Why

- **A new service, not schedule-service.** Curriculum is _what_ is taught, the timetable is _when
  and where_; they change for different reasons, and the smart scheduler later replaces only the
  timetable part. The enrolment rule needs programme enrolment, subject and course, which all live
  here, so the check is one local query.
- **Own subject copies per programme.** Agreed: the material can differ between programmes. A
  shared catalogue would force one description, one ECTS value and one code for both.
- **Course with one teacher.** "Its course" in the future teacher-enrolment rule needs exactly one
  responsible teacher per subject and semester.
- **Strict rule, admin only for now.** It is the smallest rule that is still useful; teacher
  enrolment, retakes and electives can be added without changing the data.
- **Programme enrolment here, not in people-service.** It is academic data and is only needed by
  the enrolment check; in people-service every course enrolment would cost a call to another
  service.
- **Names.** Subject / course / semester follow how students and teachers talk: you take the
  _course_ Databases this _semester_; the curriculum lists the _subject_ in semester number 1.

## Trade-offs

- One more service (chart, database, CI, about 300 MB in the cluster) and one more call between
  services (the teacher-change check).
- 300 subject rows for 10 programmes because of the copies; a subject changed in one programme is
  not changed in the others.
- A teacher or student deleted in people-service leaves dangling ids here, as in schedule-service.
- No capacity: 40 students may be planned into a room for 24; the smart scheduler adds it later.
