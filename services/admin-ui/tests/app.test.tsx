import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StrictMode } from "react";
import { vi } from "vitest";

import App from "../src/App";
import { REFRESH_KEY, createSession } from "../src/auth/session";
import { OTHER_ROLES, PORTAL } from "../src/portal";
import { count, fakeAuthService, json, me, pair, problem, store } from "./helpers";

// Shared test: the pages are per UI (decision 035), so a stand-in page replaces this UI's menu.
vi.mock("../src/nav", () => ({
  NAV: [
    {
      path: "/home",
      label: "Home",
      page: ({ user }: { user: { role: string } }) => <p>Logged in as {user.role}</p>,
    },
  ],
}));

beforeEach(() => {
  window.history.pushState({}, "", "/");
});

afterEach(() => {
  vi.unstubAllGlobals();
});

async function logIn(email = "ana@example.com", password = "correct horse battery") {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText("E-mail"), email);
  await user.type(screen.getByLabelText("Password"), password);
  await user.click(screen.getByRole("button", { name: "Log in" }));
  return user;
}

test(`a ${PORTAL.role} logs in, sees who they are, and logs out`, async () => {
  const calls = fakeAuthService({
    "POST /login": () => json(200, pair(PORTAL.role)),
    "GET /me": () => json(200, me()),
    "POST /logout": () => new Response(null, { status: 204 }),
  });
  render(<App session={createSession()} />);

  const user = await logIn();
  expect(await screen.findByText("ana@example.com")).toBeInTheDocument();
  expect(screen.getByText(/Logged in as/)).toBeInTheDocument();

  await user.click(screen.getByRole("button", { name: "Log out" }));
  expect(await screen.findByRole("button", { name: "Log in" })).toBeInTheDocument();
  expect(store().length).toBe(0);
  expect(calls.find((c) => c.path === "/logout")?.body).toEqual({ refresh_token: "refresh-1" });
});

test("a wrong password shows an error and keeps the login form", async () => {
  fakeAuthService({ "POST /login": () => problem(401) });
  render(<App session={createSession()} />);

  await logIn("ana@example.com", "wrong password");

  expect(await screen.findByRole("alert")).toHaveTextContent("Wrong e-mail or password.");
  expect(screen.getByRole("button", { name: "Log in" })).toBeInTheDocument();
  expect(store().length).toBe(0);
});

test.each(OTHER_ROLES)("a %s is told the portal is for another role", async (role) => {
  const calls = fakeAuthService({
    "POST /login": () => json(200, pair(role)),
    "POST /logout": () => new Response(null, { status: 204 }),
  });
  render(<App session={createSession()} />);

  await logIn("stud@example.com");

  expect(await screen.findByRole("alert")).toHaveTextContent(PORTAL.deniedText);
  expect(screen.queryByText(/Logged in as/)).not.toBeInTheDocument();
  expect(count(calls, "POST", "/logout")).toBe(1);
});

test("after a reload the stored session is restored without asking for a password", async () => {
  store().setItem(REFRESH_KEY, "refresh-old");
  fakeAuthService({
    "POST /refresh": () => json(200, pair(PORTAL.role, 2)),
    "GET /me": () => json(200, me()),
  });

  render(<App session={createSession()} />);

  expect(await screen.findByText("ana@example.com")).toBeInTheDocument();
  expect(screen.queryByLabelText("Password")).not.toBeInTheDocument();
});

test("after a reload an expired session shows the login form", async () => {
  store().setItem(REFRESH_KEY, "refresh-used");
  fakeAuthService({ "POST /refresh": () => problem(401) });

  render(<App session={createSession()} />);

  expect(await screen.findByRole("button", { name: "Log in" })).toBeInTheDocument();
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  expect(store().getItem(REFRESH_KEY)).toBeNull();
});

test("React's double effect in development restores the session with one refresh", async () => {
  store().setItem(REFRESH_KEY, "refresh-old");
  const calls = fakeAuthService({
    "POST /refresh": () => json(200, pair(PORTAL.role, 2)),
    "GET /me": () => json(200, me()),
  });

  render(
    <StrictMode>
      <App session={createSession()} />
    </StrictMode>,
  );

  expect(await screen.findByText("ana@example.com")).toBeInTheDocument();
  expect(count(calls, "POST", "/refresh")).toBe(1);
});

test("a logout in another tab of the device ends the login here too", async () => {
  store().setItem(REFRESH_KEY, "refresh-old");
  fakeAuthService({
    "POST /refresh": () => json(200, pair(PORTAL.role)),
    "GET /me": () => json(200, me()),
  });
  render(<App session={createSession()} />);
  expect(await screen.findByRole("button", { name: "Log out" })).toBeInTheDocument();

  store().removeItem(REFRESH_KEY);
  act(() => {
    window.dispatchEvent(new StorageEvent("storage", { key: REFRESH_KEY, newValue: null }));
  });
  expect(await screen.findByRole("button", { name: "Log in" })).toBeInTheDocument();
});

test("?email= in the address fills in the e-mail and the password gets the focus", async () => {
  window.history.pushState({}, "", "/?email=ana%40example.com");
  fakeAuthService({});
  render(<App session={createSession()} />);
  expect(await screen.findByLabelText("E-mail")).toHaveValue("ana@example.com");
  expect(screen.getByLabelText("Password")).toHaveFocus();
});
