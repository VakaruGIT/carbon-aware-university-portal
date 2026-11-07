# 041. Check-in screen with names; teachers read only their own sessions' check-ins

- Status: Accepted
- Date: 2026-11-07
- Amends (does not supersede) two trade-offs: the "counts, not names" of
  [decision 039](039-teacher-attendance-page.md) and the "any teacher may filter `GET /check-ins`
  by any student" of [decision 038](038-attendance-service.md). Everything else in 038 and 039
  stays.

## Context

The teacher's check-in screen shows only "Present: 27 of 30" (decision 039): people-service has a
multi-id filter for teachers (decision 035) but not for students, and attendance-service gives no
way to read a session's roster. A teacher wants to see **who** is present and who is missing.

Separately, `GET /check-ins` lets any teacher list the check-ins of any student or any session,
not only those of their own classes. Decision 038 accepted it; with names on screen it is the
obvious next gap.

## Decision

### 1. Names on the check-in screen

- **people-service:** `GET /students?id=a&id=b` (repeat it, at most 50), the same filter
  `/teachers` has (decision 035). For a student the list stays narrowed to their own row
  (decision 036); teachers and admins read any student, as today.
- **attendance-service:** `GET /sessions/{id}/roster` (teacher of the session, admin): the student
  ids copied at open, ordered by id, `limit` default 200, max 200, `offset`. It is a read of one
  session, so another teacher or a student gets `403`, like every by-id read (decision 036).
- **teacher-ui:** under the counts, two lists, sorted in the browser:
  - **Present:** name and check-in time, newest first, from `GET /sessions/{id}/check-ins` (already
    limited to the session's teacher and admins), polled with the counts every 5 s;
  - **Missing:** the roster minus Present, by name.
  - The roster and both lists are read **page by page until `total`** (200 per page), so a class
    of any size is complete. Names come from `GET /api/people/students?id=…`, 50 ids per call.
  - An id without a name (deleted person) shows as "Unknown student". If the roster or the names
    cannot be read (people-service down), the screen says "Names not available" and tries again
    with every count refresh; the counts and the QR never wait for it.
- **Gateway:** no change. The `people` prefix `students` covers `?id=`, the `attendance` prefix
  `sessions` covers `/sessions/{id}/roster`.

### 2. Teachers read only their own sessions' check-ins

`GET /check-ins` (not used by the screen) for role `teacher` returns only check-ins of sessions
whose `teacher_id` is the token's `person_id`, as a subquery:
`CheckIn.session_id IN (SELECT id FROM sessions WHERE teacher_id = <person_id>)`, whatever
`?session_id=` or `?student_id=` says; a teacher token without `person_id` gets an empty list.
Students keep their own rows (decision 036); admins read all. A list is narrowed, never refused,
as in decision 036.

### Tests (vital paths)

- people-service: `?id=` returns exactly those students; more than 50 → `422`; a student with `?id=`
  still sees only their own row.
- attendance-service: roster for the session's teacher and an admin; another teacher and a student
  → `403`; `GET /check-ins` for a teacher holds only their sessions' rows, also with
  `?student_id=` of a student checked in elsewhere and `?session_id=` of another teacher's
  session; no `person_id` → empty.
- teacher-ui: Missing sorted by name, "Unknown student" for an id without a record; a new check-in
  moves a name from Missing to Present; people-service down → "Names not available" while counts
  and QR stay, names appear once it is back; names asked 50 ids per call (120 ids → 50, 50, 20).

## Why

- **Same filter shape as `/teachers`.** One rule for both collections; the 50 cap keeps a request
  bounded, a class is about 30 students.
- **Roster from attendance-service, not from curriculum-service.** The screen must show the list
  the check-ins are checked against: the copy made at open (decision 038), not today's
  enrolments.
- **Names read in the UI, not joined in attendance-service.** Decision 032 keeps reads free of
  other services; a critical service should not call people-service on a read.
- **Narrow, do not refuse, for lists.** Same as decision 036: a list is a search; "your rows among
  all" has a safe answer. A read of one session or one record is refused, also as in 036.

## Trade-offs

- One more read per screen at open (roster) plus one names read per 50 students; the check-ins
  list is one more call every 5 s.
- Teachers still read any student's name and e-mail in people-service (decision 036 trade-off).
