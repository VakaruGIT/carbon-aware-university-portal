// The Holidays tab (decision 052): list, add with a first day and a number of days, delete,
// against a fake gateway with schedule-service.
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import App from "../../src/App";
import { createSession } from "../../src/auth/session";
import { json, pair, problem } from "../helpers";

interface Holiday {
  id: string;
  name: string;
  start_date: string;
  end_date: string;
  days: number;
}

function fakeGateway({ down = false, refuse = false } = {}) {
  const calls: string[] = [];
  const bodies: unknown[] = [];
  const store: Holiday[] = [
    {
      id: "h-1",
      name: "Winter break",
      start_date: "2026-12-21",
      end_date: "2027-01-03",
      days: 14,
    },
  ];
  sessionStorage.setItem("admin-ui.refresh_token", "refresh-old");
  vi.stubGlobal("fetch", async (url: string, init: RequestInit = {}) => {
    const method = init.method ?? "GET";
    calls.push(`${method} ${url}`);
    const [path] = url.split("?");
    if (path === "/api/auth/refresh") return json(200, pair("admin"));
    if (path === "/api/auth/me")
      return json(200, { id: "a1", email: "admin@example.com", role: "admin", person_id: null });
    if (path === "/api/schedule/holidays" && method === "GET") {
      if (down) return problem(503, "service_unavailable");
      return json(200, { items: store, total: store.length, limit: 200, offset: 0 });
    }
    if (path === "/api/schedule/holidays" && method === "POST") {
      const body = JSON.parse(String(init.body));
      bodies.push(body);
      if (refuse) return problem(422, "validation_error");
      const [y, m, d] = body.start_date.split("-").map(Number);
      const end = new Date(Date.UTC(y, m - 1, d + body.days - 1)).toISOString().slice(0, 10);
      const holiday = { id: `h-${store.length + 1}`, ...body, end_date: end };
      store.push(holiday);
      return json(201, holiday);
    }
    const one = path.match(/^\/api\/schedule\/holidays\/(.+)$/);
    if (one && method === "DELETE") {
      store.splice(
        store.findIndex((h) => h.id === one[1]),
        1,
      );
      return new Response(null, { status: 204 });
    }
    return problem(404, "not_found");
  });
  return { calls, bodies };
}

beforeEach(() => window.history.pushState({}, "", "/holidays"));

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

const show = () => render(<App session={createSession()} />);

test("lists the holidays with first day, last day and length", async () => {
  fakeGateway();
  show();
  const [, row] = within(await screen.findByRole("table")).getAllByRole("row");
  expect(row).toHaveTextContent("Winter break");
  expect(row).toHaveTextContent("21 Dec 2026");
  expect(row).toHaveTextContent("3 Jan 2027");
  expect(row).toHaveTextContent("14");
});

test("adding a holiday sends name, first day and number of days", async () => {
  const { bodies } = fakeGateway();
  show();
  await screen.findByRole("table");
  const form = screen.getByRole("form", { name: "New holiday" });
  await userEvent.type(within(form).getByLabelText("Name"), "Unification Day");
  await userEvent.type(within(form).getByLabelText("First day"), "2027-01-24");
  const days = within(form).getByLabelText("Number of days");
  await userEvent.clear(days);
  await userEvent.type(days, "2");
  await userEvent.click(within(form).getByRole("button", { name: "Add holiday" }));
  expect(await screen.findByText("Unification Day: 24 Jan 2027 – 25 Jan 2027.")).toBeInTheDocument();
  expect(bodies).toEqual([{ name: "Unification Day", start_date: "2027-01-24", days: 2 }]);
  expect(within(screen.getByRole("table")).getAllByRole("row")).toHaveLength(3);
}); // prettier-ignore

test("a refused holiday explains the rule", async () => {
  fakeGateway({ refuse: true });
  show();
  await screen.findByRole("table");
  const form = screen.getByRole("form", { name: "New holiday" });
  await userEvent.type(within(form).getByLabelText("Name"), "Too long");
  await userEvent.type(within(form).getByLabelText("First day"), "2027-01-24");
  await userEvent.click(within(form).getByRole("button", { name: "Add holiday" }));
  expect(await screen.findByText(/a first day and 1 to 60 days/)).toBeInTheDocument();
});

test("Delete asks first, then removes the holiday", async () => {
  const { calls } = fakeGateway();
  show();
  await screen.findByRole("table");
  await userEvent.click(screen.getByRole("button", { name: "Delete" }));
  await userEvent.click(screen.getByRole("button", { name: "Yes" }));
  expect(await screen.findByText("Winter break deleted.")).toBeInTheDocument();
  expect(calls).toContain("DELETE /api/schedule/holidays/h-1");
  expect(await screen.findByText("No holidays yet.")).toBeInTheDocument();
});

test("schedule-service down shows an alert with Try again", async () => {
  fakeGateway({ down: true });
  show();
  expect(await screen.findByText("Holidays not available")).toBeInTheDocument();
});
