# 053. Enter demo: a guided tour on the showcase and in each role UI

- Status: Accepted
- Date: 2026-12-01
- Adds a demo mode to the showcase page of [decision 016](016-showcase-ui.md) and to the role UIs
  of decisions [022](022-teacher-ui.md), [026](026-student-ui.md) and [043](043-admin-ui.md).

## Context

The project is shown in a short talk. Clicking through the portal by hand while explaining what
moves where takes long and goes wrong easily: a scenario is set too early, a page is still
loading, a move is missed. The audience also needs to know where to look.

## Decision

1. **One button, Enter demo,** on the showcase page and in the top bar of every role UI. Each
   **Next** opens the step's page, highlights one part (a ring, the rest dimmed) and explains it in
   a small box (a title and one or two short sentences). **Exit demo** or Esc ends it; a presentation clicker
   (PageDown, right arrow) acts as Next.
2. **Showcase:** the box text is at most 80 characters; the steps come from `GET /api/tour` of the demo service, and a step may apply a
   scenario (a carbon override, decision 016) before it highlights. Regions A and B are picked
   from where demo runs now, so both moves really happen. The last step goes back to live data.
3. **Role UIs:** the tour engine (`src/lib/demo.ts`, `src/components/DemoTour.tsx`) is shared and
   stays identical in the three UIs (copy rule, decision 026); the steps are per UI
   (`src/pages/demo.ts`). The UIs only read and show: a tour step never writes data.
4. **`make demo`** prepares the cluster for the talk (60 s stay, an AI scan, a demo holiday, the
   logins printed, the tabs opened); `make demo-off` undoes it.

## Why

- Our own small component instead of a tour library: about 140 lines, no new dependency in three
  UIs, and the strict CSP (`default-src 'self'`) stays as it is.
- Steps as data next to the pages: a changed page and its step change in the same commit. Tests
  check that each step is short and opens a page that exists (`tests/pages/demo-steps.test.ts`,
  and `test_tour.py` for the showcase).
- No writes in the UI tours: a talk must not leave test data behind.

## Trade-offs

- The steps follow the seed data; on an empty cluster some highlights stand alone without their
  part.
- A step whose part loads slowly waits up to 3 s, then shows the box without the highlight.
