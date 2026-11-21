// The warnings page (decision 042): the AI scan's warnings of my courses, with names, against a
// fake gateway.
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import App from "../../src/App";
import { createSession } from "../../src/auth/session";
import { json, pair, problem } from "../helpers";

const TEACHER = "t-1";
const page = (items: unknown[]) => json(200, { items, total: items.length, limit: 50, offset: 0 });

const figures = (rate: number) => ({
  sessions: 12,
  rate,
  class_rate: 0.87,
  recent_rate: 0,
  streak: 4,
  late: 2,
});

const WARNINGS = [
  {
    id: "w-1", student_id: "st-ana", course_id: "c-db", score: -0.08, features: figures(0.58),
    reason: "Missed the last 4 sessions after attending most before.", reason_source: "llm",
    created_at: "2026-11-22T03:10:00Z",
  },
  {
    id: "w-2", student_id: "st-gone", course_id: "c-db", score: -0.02, features: figures(0.75),
    reason: "Is often absent on mondays.", reason_source: "template",
    created_at: "2026-11-22T03:10:00Z",
  },
]; // prettier-ignore

interface Options {
  warnings?: unknown[];
  anomalyDown?: boolean;
  peopleDown?: boolean;
}

/** Stubs fetch with auth-service, curriculum, people and anomaly-service. */
function fakeGateway({ warnings = WARNINGS, anomalyDown = false, peopleDown = false }: Options) {
  const calls: string[] = [];
  sessionStorage.setItem("teacher-ui.refresh_token", "refresh-old");
  vi.stubGlobal("fetch", async (url: string, init: RequestInit = {}) => {
    calls.push(`${init.method ?? "GET"} ${url}`);
    const [path, query = ""] = url.split("?");
    if (path === "/api/auth/refresh") return json(200, pair("teacher"));
    if (path === "/api/auth/me")
      return json(200, {
        id: "u1",
        email: "dinu@example.com",
        role: "teacher",
        person_id: TEACHER,
      });
    if (path === "/api/anomaly/warnings")
      return anomalyDown ? problem(503, "service_unavailable") : page(warnings);
    if (path === "/api/curriculum/courses") return page([{ id: "c-db", subject_id: "s-db" }]);
    if (path === "/api/curriculum/subjects/s-db")
      return json(200, { id: "s-db", code: "BCS-1-03", name: "Databases" });
    if (path === "/api/people/students") {
      if (peopleDown) return problem(503, "service_unavailable");
      const ids = new URLSearchParams(query).getAll("id");
      return page(ids.filter((id) => id === "st-ana").map((id) => ({ id, name: "Ana Pop" })));
    }
    return problem(404, "not_found");
  });
  return calls;
}

beforeEach(() => window.history.pushState({}, "", "/warnings"));

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

const show = () => render(<App session={createSession()} />);

test("lists the warnings with student, course, attendance and the reason", async () => {
  const calls = fakeGateway({});
  show();
  const rows = await screen.findAllByRole("row");
  expect(rows).toHaveLength(3); // header + 2
  const first = within(rows[1]);
  expect(first.getByText("Ana Pop")).toBeInTheDocument();
  expect(first.getByText("BCS-1-03 Databases")).toBeInTheDocument();
  expect(first.getByText("58%")).toBeInTheDocument();
  expect(first.getByText(/Missed the last 4 sessions/)).toBeInTheDocument();
  expect(first.getByText("AI text")).toBeInTheDocument();
  const second = within(rows[2]);
  expect(second.getByText("Name not available")).toBeInTheDocument(); // no record in people
  expect(second.getByText("Standard text")).toBeInTheDocument();
  expect(screen.getByText(/Last scan:/)).toBeInTheDocument();
  expect(screen.getByText(/not a verdict/)).toBeInTheDocument();
  // My courses only: the teacher filter goes to curriculum; anomaly-service narrows by token.
  expect(calls).toContain(`GET /api/curriculum/courses?teacher_id=${TEACHER}&limit=200`);
});

test("the Warnings tab is in the menu", async () => {
  fakeGateway({});
  show();
  expect(await screen.findByRole("link", { name: "Warnings" })).toBeInTheDocument();
});

test("no warnings says so and asks for nothing else", async () => {
  const calls = fakeGateway({ warnings: [] });
  show();
  expect(await screen.findByText("No warnings")).toBeInTheDocument();
  expect(calls.some((c) => c.includes("/api/people/"))).toBe(false);
});

test("anomaly-service down shows an alert with Try again", async () => {
  fakeGateway({ anomalyDown: true });
  show();
  expect(await screen.findByText("Warnings not available")).toBeInTheDocument();
  vi.unstubAllGlobals();
  fakeGateway({});
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByText("Ana Pop")).toBeInTheDocument();
});

test("people-service down still shows the warnings, without names", async () => {
  fakeGateway({ peopleDown: true });
  show();
  const rows = await screen.findAllByRole("row");
  expect(rows).toHaveLength(3);
  expect(screen.getAllByText("Name not available")).toHaveLength(2);
});
