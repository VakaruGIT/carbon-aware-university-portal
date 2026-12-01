// The classes page (UC12): my weekly classes and adding one for my course, against a fake gateway.
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import App from "../../src/App";
import { createSession } from "../../src/auth/session";
import { json, pair, problem } from "../helpers";

const TEACHER = "t-1";
const page = (items: unknown[]) => json(200, { items, total: items.length, limit: 50, offset: 0 });

const CLASS = {
  id: "cl-1", course_id: "c-db", room_id: "r-1", weekday: "tuesday",
  start_time: "10:00", end_time: "11:30",
}; // prettier-ignore

interface Options {
  scheduleDown?: boolean;
  busy?: boolean; // POST answers 409, the room is taken
}

/** Stubs fetch with auth-service, curriculum, schedule and attendance. Returns calls and bodies. */
function fakeGateway({ scheduleDown = false, busy = false }: Options) {
  const calls: string[] = [];
  const posted: unknown[] = [];
  const classes = [CLASS];
  sessionStorage.setItem("teacher-ui.refresh_token", "refresh-old");
  vi.stubGlobal("fetch", async (url: string, init: RequestInit = {}) => {
    const method = init.method ?? "GET";
    calls.push(`${method} ${url}`);
    const [path] = url.split("?");
    if (path === "/api/auth/refresh") return json(200, pair("teacher"));
    if (path === "/api/auth/me")
      return json(200, {
        id: "u1",
        email: "dinu@example.com",
        role: "teacher",
        person_id: TEACHER,
      });
    if (path === "/api/schedule/classes" && method === "POST") {
      const body = JSON.parse(String(init.body));
      posted.push(body);
      if (busy)
        return json(409, {
          type: "room_busy",
          title: "Conflict",
          status: 409,
          detail: "Room A-101 is used on tuesday from 10:00 to 11:30 in this semester.",
        });
      classes.push({ ...CLASS, id: "cl-2", ...body });
      return json(201, { id: "cl-2" });
    }
    if (scheduleDown && path.startsWith("/api/schedule/"))
      return problem(503, "service_unavailable");
    if (path === "/api/schedule/classes") return page(classes);
    if (path === "/api/schedule/rooms")
      return page([{ id: "r-1", name: "A-101", building: "Main", capacity: 30 }]);
    if (path === "/api/curriculum/courses") return page([{ id: "c-db", subject_id: "s-db" }]);
    if (path === "/api/curriculum/subjects/s-db")
      return json(200, { id: "s-db", code: "BCS-1-03", name: "Databases" });
    if (path === "/api/attendance/sessions") return page([]);
    return problem(404, "not_found");
  });
  return { calls, posted };
}

beforeEach(() => window.history.pushState({}, "", "/classes"));

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

const show = () => render(<App session={createSession()} />);

test("lists my classes and only my courses in the form", async () => {
  const { calls } = fakeGateway({});
  show();
  const rows = await screen.findAllByRole("row");
  expect(rows).toHaveLength(2); // header + 1
  expect(within(rows[1]).getByText("BCS-1-03 Databases")).toBeInTheDocument();
  expect(within(rows[1]).getByText("Tuesday")).toBeInTheDocument();
  expect(screen.getByLabelText("Course")).toHaveDisplayValue("BCS-1-03 Databases");
  expect(screen.getByLabelText("Room")).toHaveDisplayValue("A-101 (Main, 30 seats)");
  expect(calls).toContain(`GET /api/curriculum/courses?teacher_id=${TEACHER}&limit=200`);
});

test("adding a class posts course, room, day and times, then shows it", async () => {
  const { posted } = fakeGateway({});
  show();
  await screen.findByLabelText("Course");
  await userEvent.selectOptions(screen.getByLabelText("Day"), "thursday");
  await userEvent.click(screen.getByRole("button", { name: "Add class" }));
  expect(await screen.findByText("The class was added.")).toBeInTheDocument();
  expect(posted).toEqual([
    {
      course_id: "c-db",
      room_id: "r-1",
      weekday: "thursday",
      start_time: "08:00",
      end_time: "09:30",
    },
  ]);
  await vi.waitFor(() => expect(screen.getAllByRole("row")).toHaveLength(3)); // reloaded
  expect(within(screen.getAllByRole("row")[2]).getByText("Thursday")).toBeInTheDocument();
});

test("a busy room shows schedule-service's reason", async () => {
  fakeGateway({ busy: true });
  show();
  await screen.findByLabelText("Course");
  await userEvent.click(screen.getByRole("button", { name: "Add class" }));
  expect(await screen.findByText(/Room A-101 is used on tuesday/)).toBeInTheDocument();
  expect(screen.queryByText("The class was added.")).not.toBeInTheDocument();
});

test("schedule-service down shows an alert with Try again", async () => {
  fakeGateway({ scheduleDown: true });
  show();
  expect(await screen.findByText("Classes not available")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
});

test("the Classes tab is in the menu", async () => {
  fakeGateway({});
  show();
  expect(await screen.findByRole("link", { name: "Classes" })).toBeInTheDocument();
});
