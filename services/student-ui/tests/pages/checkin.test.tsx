// The check-in page (decision 040): the link from the teacher's QR checks the student in at once,
// or right after the login; every answer of attendance-service has its message.
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StrictMode } from "react";
import { vi } from "vitest";

import App from "../../src/App";
import { createSession } from "../../src/auth/session";
import { json, pair, problem } from "../helpers";
import { fakeGateway } from "./gateway";

const CODE = "s-1.178905432.mac+/x";
const CHECK_IN = { id: "ci-1", session_id: "s-1", checked_at: "2026-11-09T08:03:00Z" };

interface Sent {
  posts: unknown[];
}

/** The fake gateway plus attendance-service: `answer` decides the check-in's reply. */
function attendance(answer: () => Response, history: unknown[] = []): Sent {
  const sent: Sent = { posts: [] };
  fakeGateway((url, init) => {
    const path = url.split("?")[0];
    if (path === "/api/attendance/check-ins" && init?.method === "POST") {
      sent.posts.push(JSON.parse(init.body as string));
      return answer();
    }
    if (path === "/api/attendance/check-ins")
      return json(200, { items: history, total: history.length, limit: 10, offset: 0 });
    return undefined;
  });
  return sent;
}

beforeEach(() => {
  window.history.pushState({}, "", `/check-in?code=${encodeURIComponent(CODE)}`);
});

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
  sessionStorage.clear();
});

test("a logged-in student is checked in at once and the code leaves the URL", async () => {
  const sent = attendance(() => json(201, CHECK_IN), [CHECK_IN]);
  render(<App session={createSession()} />);

  expect(await screen.findByText("You are checked in")).toBeInTheDocument();
  expect(sent.posts).toEqual([{ code: CODE }]);
  expect(window.location.pathname).toBe("/check-in");
  expect(window.location.search).toBe("");
  expect(await screen.findByRole("list", { name: "Your last check-ins" })).toHaveTextContent(
    "9 Nov",
  );
});

test("StrictMode still sends the code only once", async () => {
  const sent = attendance(() => json(201, CHECK_IN));
  render(
    <StrictMode>
      <App session={createSession()} />
    </StrictMode>,
  );

  expect(await screen.findByText("You are checked in")).toBeInTheDocument();
  expect(sent.posts).toHaveLength(1);
});

test("a logged-out student logs in first and is then checked in with the same code", async () => {
  const sent = attendance(() => json(201, CHECK_IN));
  localStorage.clear(); // no login on this device yet
  const stub = globalThis.fetch;
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) =>
    url === "/api/auth/login" ? json(200, pair("student")) : stub(url, init),
  );
  render(<App session={createSession()} />);
  const user = userEvent.setup();

  await user.type(await screen.findByLabelText("E-mail"), "ioana@example.com");
  await user.type(screen.getByLabelText("Password"), "a-password");
  await user.click(screen.getByRole("button", { name: "Log in" }));

  expect(await screen.findByText("You are checked in")).toBeInTheDocument();
  expect(sent.posts).toEqual([{ code: CODE }]);
  expect(localStorage.getItem("student-ui.refresh_token")).toBe("refresh-1"); // kept on the device
  expect(sessionStorage.length).toBe(0);
});

test.each([
  ["invalid_code", 422, "The code changed"],
  ["session_closed", 409, "This check-in is closed"],
  ["not_on_roster", 403, "You are not on the list of this class"],
  ["already_checked_in", 409, "You are already checked in"],
  ["forbidden", 403, "This login cannot check in"],
  ["service_unavailable", 503, "Check-in not sent"],
  ["unauthorized", 401, "Your login has ended"],
])("%s shows its message", async (type, status, title) => {
  attendance(() => problem(status, type));
  render(<App session={createSession()} />);

  expect(await screen.findByText(title)).toBeInTheDocument();
  expect(window.location.search).toBe("");
});

test("without a code the page only shows the last check-ins", async () => {
  window.history.pushState({}, "", "/check-in");
  const sent = attendance(() => json(201, CHECK_IN), []);
  render(<App session={createSession()} />);

  expect(await screen.findByText("No check-ins yet.")).toBeInTheDocument();
  expect(screen.getByText("Ready")).toBeInTheDocument();
  expect(sent.posts).toEqual([]);
});
