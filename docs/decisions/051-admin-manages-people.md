# 051. The Admin UI manages students and teachers

- Status: Accepted
- Date: 2026-12-01
- Adds a tab to the Admin UI of [decision 043](043-admin-ui.md); uses the people-service rule of
  [decision 050](050-teachers-write-own-classes.md) (only admins write people).

## Context

Spec P2 says the portal manages students and teachers, and people-service has the whole API for it
(list, create, change, delete). Since decision 050 only an admin may write it, but the Admin UI had
no page for it: adding a student meant a call to the API or `make seed`.

## Decision

- **A People tab in admin-ui** (`/people`), with a switch **Students | Teachers**:
  - a list with name, e-mail, group (students) or department (teachers), and the record's id, which
    the Users page needs to link a login to the person;
  - a search box that filters by name or e-mail in the browser;
  - **Edit** in the row (name, e-mail, group or department) and **Delete** with a "Delete …?"
    question, as on the Users page (decision 046);
  - a form to add a student or a teacher.
- It calls people-service through the gateway (`/api/people/students`, `/api/people/teachers`),
  which every host already routes; people-service refuses writes from any role but admin.
- Logins stay on the Users page. A new person gets a login there, with the id from this tab.

## Why

- The API and the rule already exist; only the screen was missing.
- Loading all records and filtering in the browser is the pattern of the Enrolments page: 300
  students and 30 teachers are a few requests of 200.
- Logins and people stay in their own services (decisions 019, 001): one form that writes both
  would need two calls that can half fail.

## Trade-offs

- Deleting a teacher who still teaches a course, or a student with enrolments, leaves ids in
  curriculum-service and schedule-service that point nowhere (decision 021); the UIs
  show "Unknown teacher". The tab says so before a delete.
- Two steps for a new person with a login (People, then Users).
