// The Users page (decision 043): list, filter, pages and the create form, against a fake gateway.
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import App from "../../src/App";
import { createSession } from "../../src/auth/session";
import { json, pair, problem } from "../helpers";

interface Row {
  id: string;
  email: string;
  role: string;
  person_id: string | null;
  created_at: string;
}

const row = (n: number, role = "student", person: string | null = `p-${n}`): Row => ({
  id: `u-${n}`,
  email: `user.${n}@example.com`,
  role,
  person_id: person,
  created_at: "2026-11-21T10:00:00Z",
});

interface Options {
  users?: Row[];
  authDown?: boolean;
  create?: Response;
  change?: Response; // forced answer of PATCH / DELETE
}

/** Stubs fetch with auth-service behind the gateway. Returns the calls and the POST bodies. */
function fakeGateway({
  users = [row(1), row(2, "teacher", null)],
  authDown,
  create,
  change,
}: Options) {
  const calls: string[] = [];
  const bodies: unknown[] = [];
  const stored = [...users];
  sessionStorage.setItem("admin-ui.refresh_token", "refresh-old");
  vi.stubGlobal("fetch", async (url: string, init: RequestInit = {}) => {
    const method = init.method ?? "GET";
    calls.push(`${method} ${url}`);
    const [path, query = ""] = url.split("?");
    if (path === "/api/auth/refresh") return json(200, pair("admin"));
    if (path === "/api/auth/me")
      return json(200, { id: "a1", email: "admin@example.com", role: "admin", person_id: null });
    if (path === "/api/auth/users" && method === "GET") {
      if (authDown) return problem(503, "service_unavailable");
      const params = new URLSearchParams(query);
      const role = params.get("role");
      const offset = Number(params.get("offset"));
      const limit = Number(params.get("limit"));
      const matching = stored.filter((u) => !role || u.role === role);
      return json(200, {
        items: matching.slice(offset, offset + limit),
        total: matching.length,
        limit,
        offset,
      });
    }
    if (path === "/api/auth/users" && method === "POST") {
      const body = JSON.parse(init.body as string);
      bodies.push(body);
      if (create) return create;
      const user = { ...row(stored.length + 1), ...body, password: undefined };
      stored.push(user);
      return json(201, user);
    }
    const one = path.match(/^\/api\/auth\/users\/(.+)$/);
    if (one && (method === "PATCH" || method === "DELETE")) {
      if (method === "PATCH") bodies.push(JSON.parse(init.body as string));
      if (change) return change;
      const at = stored.findIndex((u) => u.id === one[1]);
      if (at < 0) return problem(404, "not_found");
      if (method === "DELETE") {
        stored.splice(at, 1);
        return new Response(null, { status: 204 });
      }
      stored[at] = { ...stored[at], ...JSON.parse(init.body as string) };
      return json(200, stored[at]);
    }
    return problem(404, "not_found");
  });
  return { calls, bodies };
}

beforeEach(() => window.history.pushState({}, "", "/users"));

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

const show = () => render(<App session={createSession()} />);

async function fillForm(email: string, password = "long-enough-pw", person = "") {
  await userEvent.type(screen.getByLabelText("E-mail"), email);
  await userEvent.type(screen.getByLabelText(/^Password/), password);
  if (person) await userEvent.type(screen.getByLabelText(/Person id/), person);
  await userEvent.click(screen.getByRole("button", { name: "Create login" }));
}

test("lists the logins with role and linked person", async () => {
  const { calls } = fakeGateway({});
  show();
  const table = await screen.findByRole("table");
  const rows = within(table).getAllByRole("row");
  expect(rows).toHaveLength(3); // header + 2
  expect(within(rows[1]).getByText("user.1@example.com")).toBeInTheDocument();
  expect(within(rows[1]).getByText("student")).toBeInTheDocument();
  expect(within(rows[1]).getByText("yes")).toBeInTheDocument();
  expect(within(rows[2]).getByText("no")).toBeInTheDocument();
  expect(screen.getByText("1–2 of 2")).toBeInTheDocument();
  expect(calls).toContain("GET /api/auth/users?limit=50&offset=0");
});

test("the role filter asks auth-service for that role only", async () => {
  const { calls } = fakeGateway({});
  show();
  await screen.findByRole("table");
  await userEvent.selectOptions(screen.getByLabelText("Role", { selector: "#role-filter" }), "teacher");
  expect(await screen.findByText("1–1 of 1")).toBeInTheDocument();
  expect(calls).toContain("GET /api/auth/users?limit=50&offset=0&role=teacher");
}); // prettier-ignore

test("Next and Previous page through the logins, 50 at a time", async () => {
  const many = Array.from({ length: 60 }, (_, i) => row(i + 1));
  const { calls } = fakeGateway({ users: many });
  show();
  expect(await screen.findByText("1–50 of 60")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled();
  await userEvent.click(screen.getByRole("button", { name: "Next" }));
  expect(await screen.findByText("51–60 of 60")).toBeInTheDocument();
  expect(calls).toContain("GET /api/auth/users?limit=50&offset=50");
  expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();
});

test("creating a login sends the form and shows the new login in the list", async () => {
  const { bodies } = fakeGateway({});
  show();
  await screen.findByRole("table");
  await fillForm("new.teacher@example.com", "long-enough-pw", "3f2b8c1e-6d4a-4c55-9b0e-1a2f3c4d5e6f");
  expect(await screen.findByText("Done")).toBeInTheDocument();
  expect(bodies).toEqual([
    {
      email: "new.teacher@example.com",
      password: "long-enough-pw",
      role: "student",
      person_id: "3f2b8c1e-6d4a-4c55-9b0e-1a2f3c4d5e6f",
    },
  ]);
  expect(await screen.findByText("new.teacher@example.com")).toBeInTheDocument();
  expect(screen.getByLabelText("E-mail")).toHaveValue(""); // the form is cleared
}); // prettier-ignore

test("an empty person id is sent as null", async () => {
  const { bodies } = fakeGateway({});
  show();
  await screen.findByRole("table");
  await fillForm("admin.4@example.com");
  await screen.findByText("Done");
  expect(bodies).toEqual([expect.objectContaining({ person_id: null })]);
});

test("an e-mail already used shows its own message", async () => {
  fakeGateway({ create: problem(409, "email_taken") });
  show();
  await screen.findByRole("table");
  await fillForm("user.1@example.com");
  expect(await screen.findByText(/already exists/)).toBeInTheDocument();
  expect(screen.queryByText("Done")).not.toBeInTheDocument();
});

test("a field auth-service refuses asks to check the fields", async () => {
  fakeGateway({ create: problem(422, "validation_error") });
  show();
  await screen.findByRole("table");
  await fillForm("someone@example.com", "long-enough-pw", "not-a-uuid");
  expect(await screen.findByText(/Check the fields/)).toBeInTheDocument();
});

test("auth-service down shows an alert with Try again", async () => {
  fakeGateway({ authDown: true });
  show();
  expect(await screen.findByText("Users not available")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
});

test("Edit sends only what changed, then the list shows it", async () => {
  const { calls, bodies } = fakeGateway({});
  show();
  const table = await screen.findByRole("table");
  const first = within(table).getAllByRole("row")[1];
  await userEvent.click(within(first).getByRole("button", { name: "Edit" }));
  const form = screen.getByRole("form", { name: "Edit user.1@example.com" });
  await userEvent.selectOptions(within(form).getByLabelText("Role"), "teacher");
  await userEvent.click(within(form).getByRole("button", { name: "Save" }));
  expect(await screen.findByText("user.1@example.com changed.")).toBeInTheDocument();
  expect(calls).toContain("PATCH /api/auth/users/u-1");
  expect(bodies).toEqual([{ role: "teacher" }]); // no password, no e-mail: they did not change
});

test("Delete asks first; No keeps the login, Yes deletes it", async () => {
  const { calls } = fakeGateway({});
  show();
  const table = await screen.findByRole("table");
  const second = () => within(table).getAllByRole("row")[2];
  await userEvent.click(within(second()).getByRole("button", { name: "Delete" }));
  expect(within(second()).getByText("Delete user.2@example.com?")).toBeInTheDocument();
  await userEvent.click(within(second()).getByRole("button", { name: "No" }));
  expect(calls.some((c) => c.startsWith("DELETE"))).toBe(false);
  await userEvent.click(within(second()).getByRole("button", { name: "Delete" }));
  await userEvent.click(within(second()).getByRole("button", { name: "Yes" }));
  expect(await screen.findByText("user.2@example.com deleted.")).toBeInTheDocument();
  expect(calls).toContain("DELETE /api/auth/users/u-2");
  expect(await screen.findByText("1–1 of 1")).toBeInTheDocument();
});

test("the last admin cannot be deleted: the page says why", async () => {
  fakeGateway({ change: problem(409, "last_admin") });
  show();
  const table = await screen.findByRole("table");
  const first = within(table).getAllByRole("row")[1];
  await userEvent.click(within(first).getByRole("button", { name: "Delete" }));
  await userEvent.click(within(first).getByRole("button", { name: "Yes" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("The last admin cannot be deleted");
});

test("a cancelled password is not sent with a later edit", async () => {
  const { bodies } = fakeGateway({});
  show();
  const table = await screen.findByRole("table");
  const first = () => within(table).getAllByRole("row")[1];
  await userEvent.click(within(first()).getByRole("button", { name: "Edit" }));
  let form = screen.getByRole("form", { name: "Edit user.1@example.com" });
  await userEvent.type(within(form).getByLabelText(/New password/), "typed-then-cancelled");
  await userEvent.click(within(form).getByRole("button", { name: "Cancel" }));
  await userEvent.click(within(first()).getByRole("button", { name: "Edit" }));
  form = screen.getByRole("form", { name: "Edit user.1@example.com" });
  expect(within(form).getByLabelText(/New password/)).toHaveValue("");
  await userEvent.selectOptions(within(form).getByLabelText("Role"), "teacher");
  await userEvent.click(within(form).getByRole("button", { name: "Save" }));
  await screen.findByText("user.1@example.com changed.");
  expect(bodies).toEqual([{ role: "teacher" }]);
});

test("your own login can be neither changed nor deleted here", async () => {
  fakeGateway({ users: [{ ...row(1, "admin"), id: "a1", email: "admin@example.com" }, row(2)] });
  show();
  const table = await screen.findByRole("table");
  const mine = within(table).getAllByRole("row")[1];
  expect(within(mine).getByText("your login")).toBeInTheDocument();
  expect(within(mine).queryByRole("button", { name: "Delete" })).not.toBeInTheDocument();
  expect(within(mine).queryByRole("button", { name: "Edit" })).not.toBeInTheDocument();
});

test("deleting the only login of the last page shows the page before", async () => {
  const users = Array.from({ length: 51 }, (_, i) => row(i + 1));
  fakeGateway({ users });
  show();
  await screen.findByRole("table");
  await userEvent.click(screen.getByRole("button", { name: "Next" }));
  expect(await screen.findByText("51–51 of 51")).toBeInTheDocument();
  const table = screen.getByRole("table");
  const last = within(table).getAllByRole("row")[1];
  await userEvent.click(within(last).getByRole("button", { name: "Delete" }));
  await userEvent.click(within(last).getByRole("button", { name: "Yes" }));
  expect(await screen.findByText("1–50 of 50")).toBeInTheDocument();
});
