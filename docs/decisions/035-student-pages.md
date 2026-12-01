# 035. Student pages: per-UI pages, one combined read per owning service

- Status: Accepted; its privacy trade-off is closed by [036](036-students-read-own-data.md)
- Date: 2026-11-04
- Changes [decision 026](026-student-ui.md): the UIs are no longer pure copies; a short list of
  paths may differ per UI. Everything else stays identical and checked.

## Context

Roadmap step 29. After login a student sees only "Logged in as student". They need their week,
their courses, their programme and their profile. The data lives in three services: programme and
course enrolments, courses and subjects in curriculum-service (decision 031), weekly classes and
rooms in schedule-service (decision 032), names in people-service. Built from today's APIs, one
student's week takes about 30 calls (one per course, subject, class list and teacher).

## Decision

### Pages (student-ui)

| Page         | Path         | Shows                                                                                                                                                                                         |
| ------------ | ------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Timetable    | `/timetable` | default after login; a week with dates (`?week=`) or a month calendar (`?view=month&month=`); Previous / This week / Next within the semester; subject, code, room, teacher; a list on phones |
| My courses   | `/courses`   | code, subject, ECTS, teacher, sessions ("Mon 08:00, Thu 11:30"); total ECTS                                                                                                                   |
| My programme | `/programme` | programme, degree, ECTS; every semester number with its subjects, the current one marked                                                                                                      |
| Profile      | `/profile`   | name, e-mail, group, programme, semester number; read only                                                                                                                                    |

Tabs in the top bar (`src/nav.ts`), **React Router** for real URLs (back button, reload);
nginx already answers unknown paths with `index.html`. Loading shows skeletons; a failing service
shows an alert with "Try again"; a student without programme enrolment sees a notice.

### Per-UI paths (changes 026)

These may differ between the UIs; the copy test allows exactly them:

- `src/portal.ts` (role settings, as before);
- `src/nav.ts` (the tabs and their routes);
- `src/pages/` and `tests/pages/` (pages of that role and their tests).

Everything else (session, `App.tsx` with the router, `components/`, `lib/`, `index.css`, nginx,
Dockerfile, configs, the shared tests) stays byte-identical. teacher-ui keeps its one page.

### Combined reads, one per owning service

No read calls another service; the UI makes about 5 calls:

| Service            | New read                                | Returns                                                                                                        |
| ------------------ | --------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| curriculum-service | `GET /students/{student_id}/overview`   | programme, semester number, the current semester, its courses with subject (code, name, ECTS) and `teacher_id` |
| schedule-service   | `GET /classes?course_id=a&course_id=b…` | the classes of several courses in one call (at most 50 ids)                                                    |
| people-service     | `GET /teachers?id=a&id=b…`              | several teachers in one call (at most 50 ids)                                                                  |

plus the existing `GET /rooms`, `GET /subjects?programme_id=` and `GET /students/{id}`.

- **Dates:** every class repeats weekly from the semester's start to its end date, so the UI
  computes the dates; days outside the semester have no classes. Holidays and cancelled sessions
  are not modelled yet (TODO).
- **Current semester** is chosen by curriculum-service: the one whose dates contain today,
  otherwise the next to start, otherwise the latest; `?semester_id=` overrides it.
- No programme enrolment → `404 not_found` for the overview; the UI shows its notice. Any other
  `404` (for example a path the gateway does not route) is shown as an error.
- The gateway routes `/api/curriculum/students/…` (added to its allow-list).
- Any login may call the new reads, like every read today (see trade-offs).

## Why

- **One combined read per owner, not one endpoint that asks the others:** decision 032 keeps reads
  free of other services, so a slow people-service never takes the timetable down; 5 calls instead
  of 30 is fast enough.
- **Not a backend-for-frontend service:** one more service, chart and deployment for what three
  small reads do.
- **Pages per UI, the rest shared:** a teacher has no timetable of enrolled courses; forcing both
  UIs to ship every page would grow both. The login and session code, where a copy mistake hurts,
  stays identical and tested.
- **React Router:** tabs with URLs survive a reload and the back button; one small dependency.

## Trade-offs

- **Privacy:** the UI asks only for the logged-in student's data, but the APIs answer any login
  (as all reads today, decision 024). Students reading only their own enrolments and classes is a
  TODO for a later step.
- More API surface in three services; the multi-id filters are capped at 50 ids.
- The timetable needs four services up (auth, curriculum, schedule, people); a failing one shows an
  alert for the parts it feeds.
