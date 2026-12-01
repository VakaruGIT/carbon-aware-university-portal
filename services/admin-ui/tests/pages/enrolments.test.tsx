// The Enrolments page (UC13): pick a student, see their study, enrol them in an open course of
// their programme and semester, against a fake gateway.
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import App from "../../src/App";
import { createSession } from "../../src/auth/session";
import { json, pair, problem } from "../helpers";

const page = (items: unknown[]) => json(200, { items, total: items.length, limit: 200, offset: 0 });

const STUDENTS = [
  { id: "st-bo", name: "Bo Ionescu", email: "bo@example.com", group: "BCS-2" },
  { id: "st-ana", name: "Ana Pop", email: "ana@example.com", group: "BCS-1" },
  { id: "st-new", name: "Cy New", email: "cy@example.com", group: "BCS-1" },
];

interface Options {
  peopleDown?: boolean;
  refuse?: boolean; // POST answers 422 with curriculum-service's reason
}

/** Stubs fetch with auth-service, people and curriculum. Returns calls and POST bodies. */
function fakeGateway({ peopleDown = false, refuse = false }: Options) {
  const calls: string[] = [];
  const posted: unknown[] = [];
  const enrolled = new Set(["c-db"]);
  sessionStorage.setItem("admin-ui.refresh_token", "refresh-old");
  vi.stubGlobal("fetch", async (url: string, init: RequestInit = {}) => {
    const method = init.method ?? "GET";
    calls.push(`${method} ${url}`);
    const [path] = url.split("?");
    if (path === "/api/auth/refresh") return json(200, pair("admin"));
    if (path === "/api/auth/me")
      return json(200, { id: "a1", email: "admin@example.com", role: "admin", person_id: null });
    if (path === "/api/auth/users") return page([]);
    if (path === "/api/people/students")
      return peopleDown ? problem(503, "service_unavailable") : page(STUDENTS);
    if (path === "/api/curriculum/students/st-new/overview") return problem(404, "not_found");
    if (path === "/api/curriculum/students/st-ana/overview")
      return json(200, {
        student_id: "st-ana",
        semester_number: 1,
        programme: { id: "p-bcs", code: "BCS", name: "Computer Science" },
        semester: { id: "sem-w", name: "Winter 2026/27" },
        courses: [...enrolled].map((id) => ({
          id,
          subject: id === "c-db" ? { code: "BCS-1-03", name: "Databases" } : { code: "BCS-1-01", name: "Maths" },
        })),
      }); // prettier-ignore
    if (path === "/api/curriculum/subjects")
      return page([
        { id: "s-db", code: "BCS-1-03", name: "Databases" },
        { id: "s-ma", code: "BCS-1-01", name: "Maths" },
      ]);
    if (path === "/api/curriculum/courses")
      return page([
        { id: "c-db", subject_id: "s-db" },
        { id: "c-ma", subject_id: "s-ma" },
        { id: "c-other", subject_id: "s-of-another-programme" },
      ]);
    if (path === "/api/curriculum/course-enrolments" && method === "POST") {
      const body = JSON.parse(String(init.body));
      posted.push(body);
      if (refuse)
        return json(422, {
          type: "wrong_semester_number",
          title: "Unprocessable",
          status: 422,
          detail: "The course is for semester number 2; the student is in semester number 1.",
        });
      enrolled.add(body.course_id);
      return json(201, { id: "e-2", ...body });
    }
    return problem(404, "not_found");
  });
  return { calls, posted };
}

beforeEach(() => window.history.pushState({}, "", "/enrolments"));

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

const show = () => render(<App session={createSession()} />);

async function choose(name: RegExp) {
  const select = await screen.findByLabelText("Student");
  const option = screen.getByRole("option", { name });
  await userEvent.selectOptions(select, option);
}

test("shows the study and offers only open courses of the programme and semester", async () => {
  const { calls } = fakeGateway({});
  show();
  await choose(/Ana Pop/);
  expect(await screen.findByText("BCS Computer Science")).toBeInTheDocument();
  expect(screen.getByText(/Semester number 1, Winter 2026\/27/)).toBeInTheDocument();
  expect(screen.getByText("BCS-1-03 Databases")).toBeInTheDocument(); // already taken
  const course = screen.getByLabelText("Course");
  expect(course).toHaveDisplayValue("BCS-1-01 Maths");
  expect(course.querySelectorAll("option")).toHaveLength(1); // not Databases, not another programme
  expect(calls).toContain(
    "GET /api/curriculum/subjects?programme_id=p-bcs&semester_number=1&limit=200",
  );
});

test("Enrol posts student and course, then lists the new course", async () => {
  const { posted } = fakeGateway({});
  show();
  await choose(/Ana Pop/);
  await userEvent.click(await screen.findByRole("button", { name: "Enrol" }));
  expect(await screen.findByText("The student was enrolled.")).toBeInTheDocument();
  expect(posted).toEqual([{ student_id: "st-ana", course_id: "c-ma" }]);
  expect(await screen.findByText("BCS-1-01 Maths")).toBeInTheDocument();
  expect(screen.getByText(/No other course/)).toBeInTheDocument();
});

test("a refused enrolment shows curriculum-service's reason", async () => {
  fakeGateway({ refuse: true });
  show();
  await choose(/Ana Pop/);
  await userEvent.click(await screen.findByRole("button", { name: "Enrol" }));
  expect(await screen.findByText(/the student is in semester number 1/)).toBeInTheDocument();
  expect(screen.queryByText("The student was enrolled.")).not.toBeInTheDocument();
});

test("a student in no programme says so", async () => {
  fakeGateway({});
  show();
  await choose(/Cy New/);
  expect(await screen.findByText("No programme")).toBeInTheDocument();
});

test("the filter narrows the student list", async () => {
  fakeGateway({});
  show();
  await screen.findByLabelText("Student");
  await userEvent.type(screen.getByLabelText("Find a student"), "bo@");
  expect(screen.getByRole("option", { name: /Bo Ionescu/ })).toBeInTheDocument();
  expect(screen.queryByRole("option", { name: /Ana Pop/ })).not.toBeInTheDocument();
});

test("people-service down shows an alert with Try again", async () => {
  fakeGateway({ peopleDown: true });
  show();
  expect(await screen.findByText("Students not available")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
});

test("the Enrolments tab is in the menu", async () => {
  fakeGateway({});
  show();
  expect(await screen.findByRole("link", { name: "Enrolments" })).toBeInTheDocument();
});
