// The People tab (decision 051): students and teachers listed, searched, added, changed and
// deleted, against a fake gateway with people-service.
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import App from "../../src/App";
import { createSession } from "../../src/auth/session";
import { json, pair, problem } from "../helpers";

interface Person {
  id: string;
  name: string;
  email: string;
  group?: string;
  department?: string;
}

interface Options {
  peopleDown?: boolean;
  emailTaken?: boolean;
}

/** Stubs fetch with auth-service and people-service. Returns calls and write bodies. */
function fakeGateway({ peopleDown = false, emailTaken = false }: Options = {}) {
  const calls: string[] = [];
  const bodies: unknown[] = [];
  const store: Record<string, Person[]> = {
    students: [
      { id: "st-bo", name: "Bo Ionescu", email: "bo@example.com", group: "BCS-2" },
      { id: "st-ana", name: "Ana Pop", email: "ana@example.com", group: "BCS-1" },
    ],
    teachers: [{ id: "t-dan", name: "Dr. Dan Ilie", email: "dan@example.com", department: "CS" }],
  };
  sessionStorage.setItem("admin-ui.refresh_token", "refresh-old");
  vi.stubGlobal("fetch", async (url: string, init: RequestInit = {}) => {
    const method = init.method ?? "GET";
    calls.push(`${method} ${url}`);
    const [path] = url.split("?");
    if (path === "/api/auth/refresh") return json(200, pair("admin"));
    if (path === "/api/auth/me")
      return json(200, { id: "a1", email: "admin@example.com", role: "admin", person_id: null });
    const list = path.match(/^\/api\/people\/(students|teachers)$/);
    if (list && method === "GET") {
      if (peopleDown) return problem(503, "service_unavailable");
      const items = store[list[1]];
      return json(200, { items, total: items.length, limit: 200, offset: 0 });
    }
    if (list && method === "POST") {
      const body = JSON.parse(String(init.body));
      bodies.push(body);
      if (emailTaken) return problem(409, "email_taken");
      const person = { id: `new-${store[list[1]].length}`, ...body };
      store[list[1]].push(person);
      return json(201, person);
    }
    const one = path.match(/^\/api\/people\/(students|teachers)\/(.+)$/);
    if (one) {
      const people = store[one[1]];
      const at = people.findIndex((p) => p.id === one[2]);
      if (at < 0) return problem(404, "not_found");
      if (method === "PATCH") {
        const body = JSON.parse(String(init.body));
        bodies.push(body);
        people[at] = { ...people[at], ...body };
        return json(200, people[at]);
      }
      if (method === "DELETE") {
        people.splice(at, 1);
        return new Response(null, { status: 204 });
      }
    }
    return problem(404, "not_found");
  });
  return { calls, bodies };
}

beforeEach(() => window.history.pushState({}, "", "/people"));

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

const show = () => render(<App session={createSession()} />);

const rows = async () =>
  within(await screen.findByRole("table"))
    .getAllByRole("row")
    .slice(1);

test("lists the students by name with group and id, then the teachers", async () => {
  const { calls } = fakeGateway();
  show();
  const students = await rows();
  expect(students).toHaveLength(2);
  expect(within(students[0]).getByText("Ana Pop")).toBeInTheDocument(); // sorted by name
  expect(within(students[0]).getByText("BCS-1")).toBeInTheDocument();
  expect(within(students[0]).getByText("st-ana")).toBeInTheDocument();
  expect(calls).toContain("GET /api/people/students?limit=200&offset=0");
  await userEvent.click(screen.getByRole("button", { name: "Teachers" }));
  expect(await screen.findByText("Dr. Dan Ilie")).toBeInTheDocument();
  expect(screen.getByRole("columnheader", { name: "Department" })).toBeInTheDocument();
});

test("the search filters by name or e-mail", async () => {
  fakeGateway();
  show();
  await rows();
  await userEvent.type(screen.getByLabelText("Find"), "BO@");
  expect(await rows()).toHaveLength(1);
  expect(screen.getByText("Bo Ionescu")).toBeInTheDocument();
  expect(screen.getByText("1 of 2 students")).toBeInTheDocument();
});

test("adding a student posts name, e-mail and group, and shows the new id", async () => {
  const { bodies } = fakeGateway();
  show();
  await rows();
  const form = screen.getByRole("form", { name: "New student" });
  await userEvent.type(within(form).getByLabelText("Name"), " Cy New ");
  await userEvent.type(within(form).getByLabelText("E-mail"), "cy@example.com");
  await userEvent.type(within(form).getByLabelText("Group"), "BCS-1");
  await userEvent.click(within(form).getByRole("button", { name: "Add student" }));
  expect(await screen.findByText(/Cy New added\. Id for a login on the Users page: new-2/)).toBeInTheDocument();
  expect(bodies).toEqual([{ name: "Cy New", email: "cy@example.com", group: "BCS-1" }]);
  expect(await rows()).toHaveLength(3);
}); // prettier-ignore

test("adding a teacher sends the department", async () => {
  const { bodies } = fakeGateway();
  show();
  await rows();
  await userEvent.click(screen.getByRole("button", { name: "Teachers" }));
  const form = await screen.findByRole("form", { name: "New teacher" });
  await userEvent.type(within(form).getByLabelText("Name"), "Dr. Eva Rus");
  await userEvent.type(within(form).getByLabelText("E-mail"), "eva@example.com");
  await userEvent.type(within(form).getByLabelText("Department"), "Math");
  await userEvent.click(within(form).getByRole("button", { name: "Add teacher" }));
  await screen.findByText(/Dr\. Eva Rus added/);
  expect(bodies).toEqual([{ name: "Dr. Eva Rus", email: "eva@example.com", department: "Math" }]);
});

test("a taken e-mail is explained and nothing is added", async () => {
  fakeGateway({ emailTaken: true });
  show();
  await rows();
  const form = screen.getByRole("form", { name: "New student" });
  await userEvent.type(within(form).getByLabelText("Name"), "Ana Two");
  await userEvent.type(within(form).getByLabelText("E-mail"), "ana@example.com");
  await userEvent.type(within(form).getByLabelText("Group"), "BCS-1");
  await userEvent.click(within(form).getByRole("button", { name: "Add student" }));
  expect(await screen.findByText("Someone with this e-mail already exists.")).toBeInTheDocument();
  expect(await rows()).toHaveLength(2);
});

test("Edit changes a student in place", async () => {
  const { bodies } = fakeGateway();
  show();
  const [ana] = await rows();
  await userEvent.click(within(ana).getByRole("button", { name: "Edit" }));
  const form = screen.getByRole("form", { name: "Edit Ana Pop" });
  const group = within(form).getByLabelText("Group");
  await userEvent.clear(group);
  await userEvent.type(group, "BCS-2");
  await userEvent.click(within(form).getByRole("button", { name: "Save" }));
  expect(await screen.findByText("Ana Pop changed.")).toBeInTheDocument();
  expect(bodies).toEqual([{ name: "Ana Pop", email: "ana@example.com", group: "BCS-2" }]);
});

test("Delete asks first, then removes the person", async () => {
  const { calls } = fakeGateway();
  show();
  const [ana] = await rows();
  await userEvent.click(within(ana).getByRole("button", { name: "Delete" }));
  expect(screen.getByText(/Delete Ana Pop\?/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Yes" }));
  expect(await screen.findByText("Ana Pop deleted.")).toBeInTheDocument();
  expect(calls).toContain("DELETE /api/people/students/st-ana");
  expect(await rows()).toHaveLength(1);
});

test("people-service down shows an alert with Try again", async () => {
  fakeGateway({ peopleDown: true });
  show();
  expect(await screen.findByText("People not available")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
});

test("the People tab is in the menu", async () => {
  fakeGateway();
  show();
  expect(await screen.findByRole("link", { name: "People" })).toBeInTheDocument();
});
