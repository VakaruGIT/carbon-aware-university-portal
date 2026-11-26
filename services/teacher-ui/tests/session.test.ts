import { vi } from "vitest";

import { ApiError } from "../src/auth/api";
import {
  REFRESH_KEY,
  STORAGE_NAME,
  WrongRoleError,
  browserStore,
  createSession,
} from "../src/auth/session";
import { count, fakeAuthService, json, me, otherStore, pair, problem, store } from "./helpers";
import { OTHER_ROLES, PORTAL } from "../src/portal";

afterEach(() => {
  vi.unstubAllGlobals();
});

test("login keeps the refresh token in the UI's storage only, never the access token", async () => {
  fakeAuthService({
    "POST /login": () => json(200, pair(PORTAL.role)),
    "GET /me": () => json(200, me()),
  });
  const user = await createSession().signIn("ana@example.com", "correct horse battery");

  expect(user.email).toBe("ana@example.com");
  expect(store().getItem(REFRESH_KEY)).toBe("refresh-1");
  expect(otherStore().length).toBe(0);
  const stored = JSON.stringify({ ...store() });
  expect(stored).not.toContain("access-1");
});

test("a wrong password is an error and nothing is stored", async () => {
  const calls = fakeAuthService({ "POST /login": () => problem(401) });

  await expect(createSession().signIn("ana@example.com", "nope")).rejects.toMatchObject({
    status: 401,
  });
  expect(store().length).toBe(0);
  expect(count(calls, "POST", "/login")).toBe(1); // /login is never retried
});

test.each(OTHER_ROLES)("a %s login is refused and logged out", async (role) => {
  const calls = fakeAuthService({
    "POST /login": () => json(200, pair(role)),
    "POST /logout": () => new Response(null, { status: 204 }),
  });

  await expect(createSession().signIn("x@example.com", "password-123")).rejects.toBeInstanceOf(
    WrongRoleError,
  );
  expect(store().length).toBe(0);
  const logout = calls.find((c) => c.path === "/logout");
  expect(logout?.body).toEqual({ refresh_token: "refresh-1" });
  expect(count(calls, "GET", "/me")).toBe(0);
});

test("a reload restores the session through /refresh and stores the new pair", async () => {
  store().setItem(REFRESH_KEY, "refresh-old");
  const calls = fakeAuthService({
    "POST /refresh": () => json(200, pair(PORTAL.role, 2)),
    "GET /me": () => json(200, me()),
  });

  const user = await createSession().currentUser();

  expect(user.email).toBe("ana@example.com");
  expect(calls[0].body).toEqual({ refresh_token: "refresh-old" });
  expect(calls[1].authorization).toBe("Bearer access-2");
  expect(store().getItem(REFRESH_KEY)).toBe("refresh-2"); // refresh tokens work once
});

test("a restored session of another role is logged out", async () => {
  store().setItem(REFRESH_KEY, "refresh-old");
  const calls = fakeAuthService({
    "POST /refresh": () => json(200, pair(OTHER_ROLES[0], 2)),
    "POST /logout": () => new Response(null, { status: 204 }),
  });

  await expect(createSession().currentUser()).rejects.toBeInstanceOf(WrongRoleError);
  expect(store().length).toBe(0);
  expect(calls.find((c) => c.path === "/logout")?.body).toEqual({ refresh_token: "refresh-2" });
});

test("a failed refresh removes the stored token and is not retried", async () => {
  store().setItem(REFRESH_KEY, "refresh-used");
  const calls = fakeAuthService({ "POST /refresh": () => problem(401) });

  await expect(createSession().currentUser()).rejects.toMatchObject({ status: 401 });
  expect(store().getItem(REFRESH_KEY)).toBeNull();
  expect(count(calls, "POST", "/refresh")).toBe(1);
});

test("a network error keeps the stored token so a later reload can try again", async () => {
  store().setItem(REFRESH_KEY, "refresh-old");
  vi.stubGlobal("fetch", () => Promise.reject(new TypeError("offline")));

  await expect(createSession().currentUser()).rejects.toMatchObject({ status: 0 });
  expect(store().getItem(REFRESH_KEY)).toBe("refresh-old");
});

test("two parallel 401s trigger one refresh", async () => {
  let expired = false;
  const calls = fakeAuthService({
    "POST /login": () => json(200, pair(PORTAL.role, 1)),
    "POST /refresh": async () => {
      await new Promise((resolve) => setTimeout(resolve, 20));
      return json(200, pair(PORTAL.role, 2));
    },
    "GET /me": (call) =>
      expired && call.authorization === "Bearer access-1" ? problem(401) : json(200, me()),
  });
  const session = createSession();
  await session.signIn("ana@example.com", "password-123");
  expired = true; // the 15 minutes are over: access-1 is no longer accepted

  const [a, b] = await Promise.all([session.currentUser(), session.currentUser()]);

  expect(a.email).toBe(b.email);
  expect(count(calls, "POST", "/refresh")).toBe(1);
  expect(store().getItem(REFRESH_KEY)).toBe("refresh-2");
});

test("a second 401 after the refresh is an error, not a loop", async () => {
  store().setItem(REFRESH_KEY, "refresh-1");
  const calls = fakeAuthService({
    "POST /refresh": () => json(200, pair(PORTAL.role, 2)),
    "GET /me": () => problem(401),
  });

  await expect(createSession().currentUser()).rejects.toBeInstanceOf(ApiError);
  expect(count(calls, "POST", "/refresh")).toBe(2); // the restore, one retry after the 401, stop
  expect(count(calls, "GET", "/me")).toBe(2);
});

test("logout calls /logout and clears the session even if the call fails", async () => {
  store().setItem(REFRESH_KEY, "refresh-1");
  vi.stubGlobal("fetch", () => Promise.reject(new TypeError("offline")));

  await createSession().signOut();

  expect(store().length).toBe(0);
});

test("logout sends the stored refresh token", async () => {
  store().setItem(REFRESH_KEY, "refresh-1");
  const calls = fakeAuthService({ "POST /logout": () => new Response(null, { status: 204 }) });

  await createSession().signOut();

  expect(calls[0].body).toEqual({ refresh_token: "refresh-1" });
  expect(store().getItem(REFRESH_KEY)).toBeNull();
});

test("logging out while a refresh is running does not bring the session back", async () => {
  store().setItem(REFRESH_KEY, "refresh-1");
  const calls = fakeAuthService({
    "POST /refresh": async () => {
      await new Promise((resolve) => setTimeout(resolve, 30));
      return json(200, pair(PORTAL.role, 2));
    },
    "GET /me": () => json(200, me()),
    "POST /logout": () => new Response(null, { status: 204 }),
  });
  const session = createSession();

  const restoring = session.currentUser().catch(() => null);
  await session.signOut();
  await restoring;

  expect(store().getItem(REFRESH_KEY)).toBeNull();
  // the token the refresh issued is the one that is revoked
  expect(calls.find((c) => c.path === "/logout")?.body).toEqual({ refresh_token: "refresh-2" });
});

test("a late 401 after another call already refreshed does not rotate the token again", async () => {
  let expired = false;
  let stale = 0; // calls that were sent with the expired access token
  const calls = fakeAuthService({
    "POST /login": () => json(200, pair(PORTAL.role, 1)),
    "POST /refresh": () => json(200, pair(PORTAL.role, 2)),
    "GET /me": async (call) => {
      if (expired && call.authorization === "Bearer access-1") {
        stale += 1;
        // the first call is rejected at once, the second one only after the refresh is done
        await new Promise((resolve) => setTimeout(resolve, stale === 1 ? 5 : 80));
        return problem(401);
      }
      return json(200, me());
    },
  });
  const session = createSession();
  await session.signIn("ana@example.com", "password-123");
  expired = true;

  const [a, b] = await Promise.all([session.currentUser(), session.currentUser()]);

  expect(a.email).toBe(b.email);
  expect(stale).toBe(2);
  expect(count(calls, "POST", "/refresh")).toBe(1);
});

test("a 200 that is not JSON is an error, not a null user", async () => {
  fakeAuthService({
    "POST /login": () => new Response("<html>proxy error</html>", { status: 200 }),
  });

  await expect(createSession().signIn("ana@example.com", "password-123")).rejects.toMatchObject({
    type: "bad_response",
  });
  expect(store().length).toBe(0);
});

test("if the profile cannot be loaded after login, no half session is left", async () => {
  const calls = fakeAuthService({
    "POST /login": () => json(200, pair(PORTAL.role)),
    "GET /me": () => problem(500, "internal_error"),
    "POST /logout": () => new Response(null, { status: 204 }),
  });

  await expect(createSession().signIn("ana@example.com", "password-123")).rejects.toMatchObject({
    status: 502,
  });
  expect(store().length).toBe(0);
  expect(count(calls, "POST", "/logout")).toBe(1);
});

test("blocked browser storage falls back to memory instead of crashing", () => {
  vi.spyOn(window, STORAGE_NAME, "get").mockImplementation(() => {
    throw new DOMException("blocked", "SecurityError");
  });

  const store = browserStore();
  store.setItem(REFRESH_KEY, "refresh-1");

  expect(store.getItem(REFRESH_KEY)).toBe("refresh-1");
  store.removeItem(REFRESH_KEY);
  expect(store.getItem(REFRESH_KEY)).toBeNull();
  vi.restoreAllMocks();
});

test("a 204 without a body from a route that must answer with JSON is an error", async () => {
  fakeAuthService({ "POST /login": () => new Response(null, { status: 204 }) });

  await expect(createSession().signIn("ana@example.com", "password-123")).rejects.toMatchObject({
    type: "bad_response",
  });
  expect(store().length).toBe(0);
});

test("API reads go to the gateway path with the token and refresh once on a 401", async () => {
  store().setItem(REFRESH_KEY, "refresh-old");
  let first = true;
  const seen: (string | null)[] = [];
  vi.stubGlobal("fetch", async (url: string, init: RequestInit = {}) => {
    if (url === "/api/auth/refresh") {
      return json(200, pair(PORTAL.role, seen.length + 1));
    }
    expect(url).toBe("/api/curriculum/students/s1/overview");
    seen.push(new Headers(init.headers).get("Authorization"));
    if (first) {
      first = false;
      return problem(401);
    }
    return json(200, { ok: true });
  });
  const session = createSession();

  await expect(session.getJson("/api/curriculum/students/s1/overview")).resolves.toEqual({
    ok: true,
  });
  expect(seen).toEqual(["Bearer access-1", "Bearer access-2"]);
});

test("an API read that fails with 503 is an ApiError with that status", async () => {
  store().setItem(REFRESH_KEY, "refresh-old");
  fakeAuthService({
    "POST /refresh": () => json(200, pair(PORTAL.role)),
    "GET /api/schedule/rooms": () => problem(503, "service_unavailable"),
  });
  const error: unknown = await createSession()
    .getJson("/api/schedule/rooms")
    .catch((e: unknown) => e);
  expect(error).toBeInstanceOf(ApiError);
  expect((error as ApiError).status).toBe(503);
});

test("two tabs refreshing at once: the late one uses the token the other one stored", async () => {
  const shared = new Map<string, string>([[REFRESH_KEY, "refresh-old"]]);
  const storage = {
    getItem: (key: string) => shared.get(key) ?? null,
    setItem: (key: string, value: string) => void shared.set(key, value),
    removeItem: (key: string) => void shared.delete(key),
  };
  let used = false;
  fakeAuthService({
    "POST /refresh": (call) => {
      const token = (call.body as { refresh_token: string }).refresh_token;
      if (token === "refresh-old" && !used) {
        used = true;
        return json(200, pair(PORTAL.role, 1));
      }
      return token === "refresh-1" ? json(200, pair(PORTAL.role, 2)) : problem(401);
    },
    "GET /me": () => json(200, me()),
  });
  const first = createSession(storage);
  const second = createSession(storage);
  // The first tab rotates refresh-old; the second still sent refresh-old and gets a 401.
  await first.currentUser();
  await expect(second.currentUser()).resolves.toEqual(me());
  expect(shared.get(REFRESH_KEY)).toBe("refresh-2");
});

test("API writes send JSON with the token, refresh once on a 401 and keep the problem type", async () => {
  store().setItem(REFRESH_KEY, "refresh-old");
  let answer = problem(401);
  const calls = fakeAuthService({
    "POST /refresh": () => json(200, pair(PORTAL.role, calls.length)),
    "POST /api/attendance/sessions": () => {
      const now = answer;
      answer = json(201, { id: "s1" });
      return now;
    },
  });
  const session = createSession();

  await expect(session.postJson("/api/attendance/sessions", { class_id: "c1" })).resolves.toEqual({
    id: "s1",
  });
  const writes = calls.filter((c) => c.path === "/api/attendance/sessions");
  expect(writes.map((c) => c.body)).toEqual([{ class_id: "c1" }, { class_id: "c1" }]);
  expect(writes[0].authorization).not.toBe(writes[1].authorization);
  expect(count(calls, "POST", "/refresh")).toBe(2);

  answer = problem(409, "session_already_open");
  const error: unknown = await session
    .postJson("/api/attendance/sessions", { class_id: "c1" })
    .catch((e: unknown) => e);
  expect((error as ApiError).type).toBe("session_already_open");
});

test("sendJson changes and deletes with the token; a DELETE without a body is fine", async () => {
  store().setItem(REFRESH_KEY, "refresh-old");
  const calls = fakeAuthService({
    "POST /refresh": () => json(200, pair(PORTAL.role)),
    "PATCH /users/u2": () => json(200, { id: "u2", role: "teacher" }),
    "DELETE /users/u2": () => new Response(null, { status: 204 }),
  });
  const session = createSession();
  await expect(
    session.sendJson("PATCH", "/api/auth/users/u2", { role: "teacher" }),
  ).resolves.toEqual({ id: "u2", role: "teacher" });
  await expect(session.sendJson("DELETE", "/api/auth/users/u2")).resolves.toBeUndefined();
  const patch = calls.find((c) => c.method === "PATCH");
  expect(patch?.body).toEqual({ role: "teacher" });
  expect(patch?.authorization).toBe("Bearer access-1");
  expect(calls.find((c) => c.method === "DELETE")?.body).toBeNull();
});
