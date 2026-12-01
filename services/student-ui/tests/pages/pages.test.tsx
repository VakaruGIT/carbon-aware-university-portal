// The student pages (decision 035): built from the combined reads, only the student's own data,
// the empty state, a failing service, and the tabs.
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import App from "../../src/App";
import { createSession } from "../../src/auth/session";
import { json, problem } from "../helpers";
import { STUDENT, fakeGateway } from "./gateway";

beforeEach(() => {
  window.history.pushState({}, "", "/");
  // "Today" is Wednesday 4 Nov 2026, inside Winter 2026/27; only Date is faked, timers run.
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date(2026, 10, 4, 10, 0));
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  localStorage.clear();
});

test("after login the timetable shows this week with dates and each session", async () => {
  fakeGateway();
  render(<App session={createSession()} />);

  expect(await screen.findByText("Week of 2 – 6 Nov 2026")).toBeInTheDocument();
  const grid = screen.getByRole("table");
  const rows = within(grid).getAllByRole("row");
  expect(rows[0]).toHaveTextContent("Mon 2 Nov");
  expect(rows[0]).toHaveTextContent("Fri 6 Nov");
  expect(within(rows[0]).getByText("Wed 4 Nov")).toHaveAttribute("aria-current", "date");
  // 08:00 row, Monday column: Databases in S101 with Dr. Tudor Dinu
  expect(rows[1]).toHaveTextContent("08:00–11:00");
  expect(rows[1]).toHaveTextContent("Databases");
  expect(rows[1]).toHaveTextContent("BCS-1-03 · S101");
  expect(rows[1]).toHaveTextContent("Dr. Tudor Dinu");
  expect(rows[3]).toHaveTextContent("Programming 1");
  expect(screen.getByText(/Semester runs 1 Oct 2026 – 31 Jan 2027/)).toBeInTheDocument();
  expect(window.location.pathname).toBe("/timetable");
});

test("Next and Previous move by week and keep it in the URL", async () => {
  fakeGateway();
  render(<App session={createSession()} />);
  const user = userEvent.setup();

  await user.click(await screen.findByRole("button", { name: "Next ›" }));
  expect(await screen.findByText("Week of 9 – 13 Nov 2026")).toBeInTheDocument();
  expect(window.location.search).toBe("?week=2026-11-09");
  await user.click(screen.getByRole("button", { name: "‹ Previous" }));
  await user.click(screen.getByRole("button", { name: "‹ Previous" }));
  expect(await screen.findByText("Week of 26 – 30 Oct 2026")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "This week" }));
  expect(await screen.findByText("Week of 2 – 6 Nov 2026")).toBeInTheDocument();
});

test("the first and last week stop at the semester and days outside it have no classes", async () => {
  fakeGateway();
  window.history.pushState({}, "", "/timetable?week=2026-08-03"); // long before the semester
  render(<App session={createSession()} />);

  expect(await screen.findByText("Week of 28 Sept – 2 Oct 2026")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "‹ Previous" })).toBeDisabled();
  const rows = within(screen.getByRole("table")).getAllByRole("row");
  expect(rows[1]).not.toHaveTextContent("Databases"); // Mon 28 Sep: before the start
  expect(rows[2]).toHaveTextContent("Databases"); // Thu 1 Oct, 11:30: first day
});

const WINTER_BREAK = (url: string) =>
  url.startsWith("/api/schedule/holidays")
    ? json(200, {
        items: [{ name: "Winter break", start_date: "2026-11-09", end_date: "2026-11-10" }],
        total: 1,
      })
    : undefined;

test("a holiday shows its name and no classes in the week (decision 052)", async () => {
  fakeGateway(WINTER_BREAK);
  window.history.pushState({}, "", "/timetable?week=2026-11-09");
  render(<App session={createSession()} />);

  expect(await screen.findByText("Week of 9 – 13 Nov 2026")).toBeInTheDocument();
  const rows = within(screen.getByRole("table")).getAllByRole("row");
  expect(rows[0]).toHaveTextContent("Mon 9 NovHoliday: Winter break");
  expect(rows[0]).toHaveTextContent("Tue 10 NovHoliday: Winter break");
  expect(rows[0]).not.toHaveTextContent("Wed 11 NovHoliday");
  expect(rows[1]).not.toHaveTextContent("Databases"); // Monday 08:00 is free on the holiday
});

test("a holiday shows in the month view, without its classes (decision 052)", async () => {
  fakeGateway(WINTER_BREAK);
  window.history.pushState({}, "", "/timetable?view=month&month=2026-11");
  render(<App session={createSession()} />);

  const nine = await screen.findByRole("button", { name: "Open the week of Monday 9 November" });
  expect(nine).toHaveTextContent("Holiday: Winter break");
  expect(nine).not.toHaveTextContent("Databases");
  const sixteen = screen.getByRole("button", { name: "Open the week of Monday 16 November" });
  expect(sixteen).toHaveTextContent("Databases");
  expect(sixteen).not.toHaveTextContent("Holiday");
});

test("the last week of the semester has no Next", async () => {
  fakeGateway();
  window.history.pushState({}, "", "/timetable?week=2027-03-01");
  render(<App session={createSession()} />);

  expect(await screen.findByText("Week of 25 – 29 Jan 2027")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Next ›" })).toBeDisabled();
});

test("the month view lists the sessions per day and a day opens its week", async () => {
  fakeGateway();
  render(<App session={createSession()} />);
  const user = userEvent.setup();

  await user.click(await screen.findByRole("button", { name: "Month" }));
  expect(await screen.findByText("November 2026")).toBeInTheDocument();
  expect(window.location.search).toBe("?view=month&month=2026-11");
  const monday = screen.getByRole("button", { name: "Open the week of Monday 2 November" });
  expect(monday).toHaveTextContent("08:00 Databases");
  const saturday = screen.getByRole("button", { name: "Open the week of Saturday 7 November" });
  expect(saturday).toHaveTextContent(/^7$/);

  await user.click(screen.getByRole("button", { name: "Open the week of Tuesday 10 November" }));
  expect(await screen.findByText("Week of 9 – 13 Nov 2026")).toBeInTheDocument();
  expect(window.location.search).toBe("?week=2026-11-09");
});

test("the month view stops at the semester's months", async () => {
  fakeGateway();
  window.history.pushState({}, "", "/timetable?view=month&month=2027-01");
  render(<App session={createSession()} />);

  expect(await screen.findByText("January 2027")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Next ›" })).toBeDisabled();
  await userEvent.setup().click(screen.getByRole("button", { name: "This month" }));
  expect(await screen.findByText("November 2026")).toBeInTheDocument();
});

test("outside the semester the timetable opens on its first week", async () => {
  vi.setSystemTime(new Date(2026, 7, 15)); // 15 Aug 2026
  fakeGateway();
  render(<App session={createSession()} />);

  expect(await screen.findByText("Week of 28 Sept – 2 Oct 2026")).toBeInTheDocument();
});

test("the pages ask only for the logged-in student's data, in a few combined calls", async () => {
  const urls = fakeGateway();
  render(<App session={createSession()} />);
  await screen.findByRole("table");

  const data = urls.filter((u) => !u.startsWith("/api/auth/"));
  expect(data).toContain(`/api/curriculum/students/${STUDENT}/overview`);
  expect(data.find((u) => u.startsWith("/api/schedule/classes"))).toContain(
    "course_id=c-db&course_id=c-prog",
  );
  expect(data.find((u) => u.startsWith("/api/people/teachers"))).toContain("id=t-dinu&id=t-popa");
  expect(data).toHaveLength(5); // overview, classes, rooms, teachers, holidays
  expect(data.every((u) => !u.includes("student_id=") || u.includes(STUDENT))).toBe(true);
});

test("my courses lists every course with ECTS, teacher, sessions and the total", async () => {
  fakeGateway();
  render(<App session={createSession()} />);
  const user = userEvent.setup();

  await user.click(await screen.findByRole("link", { name: "My courses" }));

  expect(window.location.pathname).toBe("/courses");
  const table = await screen.findByRole("table");
  const db = within(table).getByText("Databases").closest("tr")!;
  expect(db).toHaveTextContent("BCS-1-03");
  expect(db).toHaveTextContent("Dr. Tudor Dinu");
  expect(db).toHaveTextContent("Mon 08:00");
  expect(db).toHaveTextContent("Thu 11:30");
  expect(within(table).getByText("Total").closest("tr")).toHaveTextContent("10");
});

test("my programme shows every semester number and marks the current one", async () => {
  fakeGateway();
  window.history.pushState({}, "", "/programme");
  render(<App session={createSession()} />);

  const current = await screen.findByText("Current");
  expect(current.closest("[data-slot=card]")).toHaveTextContent("Semester 1");
  expect(screen.getByText("Semester 6")).toBeInTheDocument();
  expect(screen.getByText("Algorithms 1")).toBeInTheDocument();
});

test("profile shows name, group and programme", async () => {
  fakeGateway();
  window.history.pushState({}, "", "/profile");
  render(<App session={createSession()} />);

  expect(await screen.findByText("Ioana Moldovan")).toBeInTheDocument();
  expect(screen.getByText("A1")).toBeInTheDocument();
  expect(screen.getByText("Computer Science (BCS)")).toBeInTheDocument();
});

test("a student without programme enrolment sees a notice, not an empty grid", async () => {
  fakeGateway((url) => (url.includes("/overview") ? problem(404, "not_found") : undefined));
  render(<App session={createSession()} />);

  expect(await screen.findByText(/not enrolled in a study programme yet/)).toBeInTheDocument();
  expect(screen.queryByRole("table")).not.toBeInTheDocument();
});

test("a failing service shows an alert, and Try again loads the page", async () => {
  let down = true;
  fakeGateway((url) =>
    down && url.startsWith("/api/schedule/classes")
      ? problem(503, "service_unavailable")
      : undefined,
  );
  render(<App session={createSession()} />);

  expect(await screen.findByText("Timetable not available")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Log out" })).toBeInTheDocument(); // the shell works
  down = false;
  await userEvent.setup().click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByRole("table")).toBeInTheDocument();
});

test("a 404 of the gateway (route not public) is an error, not 'not enrolled'", async () => {
  fakeGateway((url) =>
    url.includes("/overview") ? new Response("<html>Not Found</html>", { status: 404 }) : undefined,
  );
  render(<App session={createSession()} />);

  expect(await screen.findByText("Timetable not available")).toBeInTheDocument();
  expect(screen.queryByText(/not enrolled/)).not.toBeInTheDocument();
});
