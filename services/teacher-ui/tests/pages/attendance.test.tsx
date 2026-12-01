// The attendance page (decision 039): my classes, starting a check-in, the rotating QR, the
// counts and ending it, against a fake gateway.
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import App from "../../src/App";
import { createSession } from "../../src/auth/session";
import { TIMING, checkInLink, readNames, readRoster } from "../../src/pages/attendance";
import { json, pair, problem } from "../helpers";

const TEACHER = "t-1";
const page = (items: unknown[]) => json(200, { items, total: items.length, limit: 50, offset: 0 });

interface Gateway {
  calls: string[]; // "GET /api/..." with the query
  sessions: Map<string, Record<string, unknown>>;
  codes: number; // how many codes were handed out
  checkIns: { student_id: string; checked_at: string }[]; // of every session
  peopleDown: boolean;
}

// The roster of every fake session: 3 students, one without a record in people-service.
const ROSTER = ["st-ana", "st-bob", "st-gone"];
const NAMES: Record<string, string> = { "st-ana": "Ana Pop", "st-bob": "Bob Ionescu" };

type Override = (method: string, path: string, body: unknown) => Response | undefined;

/** Stubs fetch with auth-service, schedule, curriculum and attendance. */
function fakeGateway(override: Override = () => undefined): Gateway {
  const gw: Gateway = { calls: [], sessions: new Map(), codes: 0, checkIns: [], peopleDown: false };
  sessionStorage.setItem("teacher-ui.refresh_token", "refresh-old");
  vi.stubGlobal("fetch", async (url: string, init: RequestInit = {}) => {
    const method = init.method ?? "GET";
    const body = init.body ? JSON.parse(init.body as string) : null;
    gw.calls.push(`${method} ${url}`);
    const [path, query = ""] = url.split("?");
    const special = override(method, path, body);
    if (special) return special;
    if (path === "/api/auth/refresh") return json(200, pair("teacher"));
    if (path === "/api/auth/me")
      return json(200, {
        id: "u1",
        email: "dinu@example.com",
        role: "teacher",
        person_id: TEACHER,
      });
    if (path === "/api/schedule/classes")
      return page([
        { id: "k-thu", course_id: "c-db", room_id: "r2", weekday: "thursday", start_time: "11:30", end_time: "14:30" },
        { id: "k-mon", course_id: "c-db", room_id: "r1", weekday: "monday", start_time: "08:00", end_time: "11:00" },
      ]); // prettier-ignore
    if (path === "/api/curriculum/courses") return page([{ id: "c-db", subject_id: "s-db" }]);
    if (path === "/api/curriculum/subjects/s-db")
      return json(200, { id: "s-db", code: "BCS-1-03", name: "Databases" });
    if (path === "/api/schedule/rooms")
      return page([
        { id: "r1", name: "S101" },
        { id: "r2", name: "S102" },
      ]);
    if (path === "/api/attendance/sessions" && method === "GET") {
      const open = [...gw.sessions.values()].filter((s) => s.closed_at === null);
      const klass = new URLSearchParams(query).get("class_id");
      return page(open.filter((s) => !klass || s.class_id === klass));
    }
    if (path === "/api/attendance/sessions" && method === "POST") {
      const id = `s-${gw.sessions.size + 1}`;
      const created = {
        id,
        class_id: (body as { class_id: string }).class_id,
        opened_at: "2026-11-09T08:02:00Z",
        closes_at: "2099-01-01T00:00:00Z",
        closed_at: null,
        roster_size: 30,
        check_in_count: 0,
      };
      gw.sessions.set(id, created);
      return json(201, created);
    }
    if (path === "/api/people/students") {
      if (gw.peopleDown) return problem(503, "service_unavailable");
      const ids = new URLSearchParams(query).getAll("id");
      return page(ids.filter((id) => NAMES[id]).map((id) => ({ id, name: NAMES[id] })));
    }
    if (/^\/api\/attendance\/sessions\/[^/]+\/roster$/.test(path))
      return page(ROSTER.map((student_id) => ({ student_id })));
    if (/^\/api\/attendance\/sessions\/[^/]+\/check-ins$/.test(path)) return page(gw.checkIns);
    const match = path.match(/^\/api\/attendance\/sessions\/([^/]+)(\/code|\/close)?$/);
    const found = match && gw.sessions.get(match[1]);
    if (match && !found) return problem(404, "not_found");
    if (found && match![2] === "/code") {
      if (found.closed_at !== null) return problem(409, "session_closed");
      gw.codes += 1;
      return json(200, { code: `${found.id}.${gw.codes}.mac`, expires_in: 1 });
    }
    if (found && match![2] === "/close") {
      found.closed_at = "2026-11-09T08:10:00Z";
      return json(200, found);
    }
    if (found) return json(200, found);
    return problem(404, "not_found");
  });
  return gw;
}

beforeEach(() => {
  window.history.pushState({}, "", "/attendance");
  TIMING.secondMs = 20; // the screen's clock runs 50 x faster in the tests
  TIMING.countsMs = 60;
});

afterEach(() => {
  TIMING.secondMs = 1000;
  TIMING.countsMs = 5000;
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

const qrValue = () => screen.getByRole("img", { name: "Check-in QR code" });

test("my classes are listed by weekday with subject, time and room", async () => {
  fakeGateway();
  render(<App session={createSession()} />);

  const rows = within(await screen.findByRole("table")).getAllByRole("row");
  expect(rows[1]).toHaveTextContent("BCS-1-03 Databases");
  expect(rows[1]).toHaveTextContent("Monday08:00–11:00S101");
  expect(rows[2]).toHaveTextContent("Thursday11:30–14:30S102");
  expect(within(rows[1]).getByRole("button", { name: "Start check-in" })).toBeEnabled();
});

test("only my classes and subjects are asked for", async () => {
  const gw = fakeGateway();
  render(<App session={createSession()} />);
  await screen.findByRole("table");

  expect(gw.calls).toContain(`GET /api/schedule/classes?teacher_id=${TEACHER}&limit=200`);
  expect(gw.calls).toContain(`GET /api/curriculum/courses?teacher_id=${TEACHER}&limit=200`);
  expect(gw.calls).toContain("GET /api/curriculum/subjects/s-db");
});

test("start check-in opens the screen with the QR, the countdown and the counts", async () => {
  const gw = fakeGateway();
  render(<App session={createSession()} />);
  const user = userEvent.setup();

  const rows = within(await screen.findByRole("table")).getAllByRole("row");
  await user.click(within(rows[1]).getByRole("button", { name: "Start check-in" }));

  expect(await screen.findByText("Check-in open")).toBeInTheDocument();
  expect(gw.calls).toContain("POST /api/attendance/sessions");
  expect(window.location.search).toBe("?session=s-1");
  expect(await screen.findByText("Present: 0 of 30")).toBeInTheDocument();
  expect(qrValue()).toBeInTheDocument();
  expect(screen.getByText(/Changes in \d s/)).toBeInTheDocument();
  const link = screen.getByRole("link", { name: "Open check-in link" });
  expect(link.getAttribute("href")).toMatch(/\/check-in\?code=s-1\.\d+\.mac$/);
});

test("the QR link points at the student portal on the same host and port", () => {
  const link = (host: string) => checkInLink("s-1.5.ab+c/d", { protocol: "https:", host });
  expect(link("teacher.localhost:8443")).toBe(
    "https://student.localhost:8443/check-in?code=s-1.5.ab%2Bc%2Fd",
  );
  expect(link("teacher.192-168-1-23.sslip.io:9443")).toBe(
    "https://student.192-168-1-23.sslip.io:9443/check-in?code=s-1.5.ab%2Bc%2Fd",
  );
});

test("the code is fetched again when it runs out and the counts refresh", async () => {
  const gw = fakeGateway();
  window.history.pushState({}, "", "/attendance");
  render(<App session={createSession()} />);
  const user = userEvent.setup();
  const rows = within(await screen.findByRole("table")).getAllByRole("row");
  await user.click(within(rows[1]).getByRole("button", { name: "Start check-in" }));
  await screen.findByRole("img", { name: "Check-in QR code" });

  await waitFor(() => expect(gw.codes).toBeGreaterThanOrEqual(3));
  gw.sessions.get("s-1")!.check_in_count = 27;
  expect(await screen.findByText("Present: 27 of 30")).toBeInTheDocument();
});

test("End check-in closes the session and shows the final count", async () => {
  const gw = fakeGateway();
  render(<App session={createSession()} />);
  const user = userEvent.setup();
  const rows = within(await screen.findByRole("table")).getAllByRole("row");
  await user.click(within(rows[1]).getByRole("button", { name: "Start check-in" }));
  await screen.findByRole("img", { name: "Check-in QR code" });

  await user.click(screen.getByRole("button", { name: "End check-in" }));
  expect(await screen.findByText("Check-in closed")).toBeInTheDocument();
  expect(screen.getByText("Present: 0 of 30")).toBeInTheDocument();
  expect(gw.calls).toContain("POST /api/attendance/sessions/s-1/close");
  const codes = gw.codes;
  await new Promise((r) => setTimeout(r, 5 * TIMING.secondMs));
  expect(gw.codes).toBe(codes); // no code is asked for after the end
});

test("a session that closed by itself shows the final count", async () => {
  const gw = fakeGateway();
  gw.sessions.set("s-9", {
    id: "s-9",
    class_id: "k-mon",
    opened_at: "2026-11-09T08:02:00Z",
    closes_at: "2099-01-01T00:00:00Z",
    closed_at: null,
    roster_size: 30,
    check_in_count: 12,
  });
  window.history.pushState({}, "", "/attendance?session=s-9");
  render(<App session={createSession()} />);
  await screen.findByRole("img", { name: "Check-in QR code" });

  gw.sessions.get("s-9")!.closed_at = "2026-11-09T08:17:00Z"; // the 15 minutes are over
  expect(await screen.findByText("Check-in closed")).toBeInTheDocument();
  expect(screen.getByText("Present: 12 of 30")).toBeInTheDocument();
});

test("a class with an open session offers Show QR, and a reload keeps the screen", async () => {
  const gw = fakeGateway();
  gw.sessions.set("s-7", {
    id: "s-7",
    class_id: "k-thu",
    opened_at: "2026-11-09T08:02:00Z",
    closes_at: "2099-01-01T00:00:00Z",
    closed_at: null,
    roster_size: 25,
    check_in_count: 3,
  });
  render(<App session={createSession()} />);
  const user = userEvent.setup();

  const rows = within(await screen.findByRole("table")).getAllByRole("row");
  await user.click(within(rows[2]).getByRole("button", { name: "Show QR" }));
  expect(await screen.findByText("Present: 3 of 25")).toBeInTheDocument();
  expect(window.location.search).toBe("?session=s-7");
  expect(gw.calls).not.toContain("POST /api/attendance/sessions");

  await user.click(screen.getByRole("button", { name: "‹ My classes" }));
  expect(await screen.findByRole("table")).toBeInTheDocument();
  expect(window.location.search).toBe("");
});

test("session_already_open opens the session that is already running", async () => {
  fakeGateway((method, path) => {
    if (method === "POST" && path === "/api/attendance/sessions")
      return problem(409, "session_already_open");
    if (method === "GET" && path === "/api/attendance/sessions/s-other")
      return json(200, {
        id: "s-other",
        class_id: "k-mon",
        opened_at: "2026-11-09T08:00:00Z",
        closes_at: "2099-01-01T00:00:00Z",
        closed_at: null,
        roster_size: 30,
        check_in_count: 5,
      });
    if (method === "GET" && path === "/api/attendance/sessions/s-other/code")
      return json(200, { code: "s-other.1.mac", expires_in: 10 });
    return undefined;
  });
  // The list said "no open session" a moment ago; another tab opened one meanwhile.
  let listed = false;
  const fetchMock = globalThis.fetch;
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    if (url.startsWith("/api/attendance/sessions?open=true&class_id=k-mon")) {
      listed = true;
      return page([{ id: "s-other", class_id: "k-mon" }]);
    }
    return fetchMock(url, init);
  });
  render(<App session={createSession()} />);
  const user = userEvent.setup();

  const rows = within(await screen.findByRole("table")).getAllByRole("row");
  await user.click(within(rows[1]).getByRole("button", { name: "Start check-in" }));
  expect(await screen.findByText("Present: 5 of 30")).toBeInTheDocument();
  expect(listed).toBe(true);
  expect(window.location.search).toBe("?session=s-other");
});

test("a failing service shows the alert with Try again", async () => {
  let down = true;
  fakeGateway((_method, path) =>
    down && path === "/api/schedule/classes" ? problem(503, "service_unavailable") : undefined,
  );
  render(<App session={createSession()} />);
  const user = userEvent.setup();

  expect(await screen.findByText("Your classes not available")).toBeInTheDocument();
  down = false;
  await user.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByRole("table")).toBeInTheDocument();
});

test("a start that fails says so and stays on the list", async () => {
  fakeGateway((method, path) =>
    method === "POST" && path === "/api/attendance/sessions"
      ? problem(503, "service_unavailable")
      : undefined,
  );
  render(<App session={createSession()} />);
  const user = userEvent.setup();

  const rows = within(await screen.findByRole("table")).getAllByRole("row");
  await user.click(within(rows[1]).getByRole("button", { name: "Start check-in" }));
  expect(
    await screen.findByText("The check-in could not start. Try again in a moment."),
  ).toBeInTheDocument();
  expect(window.location.search).toBe("");
});

test("a holiday is named and no check-in starts (decision 052)", async () => {
  fakeGateway((method, path) =>
    method === "POST" && path === "/api/attendance/sessions"
      ? json(409, {
          type: "holiday",
          title: "Holiday",
          status: 409,
          detail: "2026-12-24 is a holiday (Winter break): no check-in today.",
        })
      : undefined,
  );
  render(<App session={createSession()} />);
  const user = userEvent.setup();
  const rows = within(await screen.findByRole("table")).getAllByRole("row");
  await user.click(within(rows[1]).getByRole("button", { name: "Start check-in" }));
  expect(
    await screen.findByText("2026-12-24 is a holiday (Winter break): no check-in today."),
  ).toBeInTheDocument();
  expect(window.location.search).toBe("");
});

test("present and missing names: a check-in moves a name, an unknown id says so", async () => {
  const gw = fakeGateway();
  render(<App session={createSession()} />);
  const user = userEvent.setup();
  const rows = within(await screen.findByRole("table")).getAllByRole("row");
  await user.click(within(rows[1]).getByRole("button", { name: "Start check-in" }));

  const missing = await screen.findByRole("list", { name: "Missing" });
  expect(
    within(missing)
      .getAllByRole("listitem")
      .map((li) => li.textContent),
  ).toEqual(["Ana Pop", "Bob Ionescu", "Unknown student"]);
  gw.checkIns.push({ student_id: "st-bob", checked_at: "2026-11-09T08:03:00Z" });
  const present = await screen.findByRole("list", { name: "Present" });
  await waitFor(() => expect(present).toHaveTextContent("Bob Ionescu"));
  expect(screen.getByRole("list", { name: "Missing" })).not.toHaveTextContent("Bob Ionescu");
});

test("names not available while people-service is down; counts stay; names come back", async () => {
  const gw = fakeGateway();
  gw.peopleDown = true;
  render(<App session={createSession()} />);
  const user = userEvent.setup();
  const rows = within(await screen.findByRole("table")).getAllByRole("row");
  await user.click(within(rows[1]).getByRole("button", { name: "Start check-in" }));

  expect(await screen.findByText("Names not available.")).toBeInTheDocument();
  expect(screen.getByText("Present: 0 of 30")).toBeInTheDocument();
  expect(qrValue()).toBeInTheDocument();
  gw.peopleDown = false;
  expect(await screen.findByRole("list", { name: "Missing" })).toHaveTextContent("Ana Pop");
});

test("names are asked for 50 ids per call", async () => {
  const urls: string[] = [];
  const ids = Array.from({ length: 120 }, (_, i) => `st-${i}`);
  const api = {
    getJson: async (url: string) => {
      urls.push(url);
      return { items: [], total: 0 } as never;
    },
    postJson: async () => ({}) as never,
    sendJson: async () => ({}) as never,
  };
  await readNames(api, ids);
  expect(urls.map((u) => new URLSearchParams(u.split("?")[1]).getAll("id").length)).toEqual([
    50, 50, 20,
  ]);
});

test("Present is newest first, also with and without fractions of a second", async () => {
  const gw = fakeGateway();
  gw.checkIns.push(
    { student_id: "st-ana", checked_at: "2026-11-09T08:03:00Z" },
    { student_id: "st-bob", checked_at: "2026-11-09T08:03:00.250000Z" },
  );
  render(<App session={createSession()} />);
  const user = userEvent.setup();
  const rows = within(await screen.findByRole("table")).getAllByRole("row");
  await user.click(within(rows[1]).getByRole("button", { name: "Start check-in" }));

  const present = await screen.findByRole("list", { name: "Present" });
  await waitFor(() => expect(within(present).getAllByRole("listitem")).toHaveLength(2));
  expect(within(present).getAllByRole("listitem")[0]).toHaveTextContent("Bob Ionescu");
});

test("a failing check-ins list never hides the QR or the counts", async () => {
  fakeGateway((_method, path) =>
    /\/check-ins$/.test(path) ? problem(500, "internal_error") : undefined,
  );
  render(<App session={createSession()} />);
  const user = userEvent.setup();
  const rows = within(await screen.findByRole("table")).getAllByRole("row");
  await user.click(within(rows[1]).getByRole("button", { name: "Start check-in" }));

  expect(await screen.findByRole("img", { name: "Check-in QR code" })).toBeInTheDocument();
  expect(screen.getByText("Present: 0 of 30")).toBeInTheDocument();
  expect(screen.queryByText(/could not be updated/)).not.toBeInTheDocument();
});

test("the roster is read page by page until total", async () => {
  const urls: string[] = [];
  const api = {
    getJson: async (url: string) => {
      urls.push(url);
      const offset = Number(new URLSearchParams(url.split("?")[1]).get("offset"));
      const size = Math.min(200, 250 - offset);
      const items = Array.from({ length: size }, (_, i) => ({ student_id: `st-${offset + i}` }));
      return { items, total: 250 } as never;
    },
    postJson: async () => ({}) as never,
    sendJson: async () => ({}) as never,
  };
  const roster = await readRoster(api, "s-1");
  expect(roster).toHaveLength(250);
  expect(urls.map((u) => new URLSearchParams(u.split("?")[1]).get("offset"))).toEqual(["0", "200"]);
});
