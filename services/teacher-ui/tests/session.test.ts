import { vi } from "vitest";

import { ApiError } from "../src/auth/api";
import { REFRESH_KEY, WrongRoleError, createSession } from "../src/auth/session";
import { count, fakeAuthService, json, me, pair, problem } from "./helpers";

afterEach(() => {
  vi.unstubAllGlobals();
});

test("login keeps the refresh token in sessionStorage only, never the access token", async () => {
  fakeAuthService({
    "POST /login": () => json(200, pair("teacher")),
    "GET /me": () => json(200, me()),
  });
  const user = await createSession().signIn("ana@uni.example", "correct horse battery");

  expect(user.email).toBe("ana@uni.example");
  expect(sessionStorage.getItem(REFRESH_KEY)).toBe("refresh-1");
  expect(localStorage.length).toBe(0);
  const stored = JSON.stringify({ ...sessionStorage });
  expect(stored).not.toContain("access-1");
});

test("a wrong password is an error and nothing is stored", async () => {
  const calls = fakeAuthService({ "POST /login": () => problem(401) });

  await expect(createSession().signIn("ana@uni.example", "nope")).rejects.toMatchObject({
    status: 401,
  });
  expect(sessionStorage.length).toBe(0);
  expect(count(calls, "POST", "/login")).toBe(1); // /login is never retried
});

test.each(["student", "admin"] as const)("a %s login is refused and logged out", async (role) => {
  const calls = fakeAuthService({
    "POST /login": () => json(200, pair(role)),
    "POST /logout": () => new Response(null, { status: 204 }),
  });

  await expect(createSession().signIn("x@uni.example", "password-123")).rejects.toBeInstanceOf(
    WrongRoleError,
  );
  expect(sessionStorage.length).toBe(0);
  const logout = calls.find((c) => c.path === "/logout");
  expect(logout?.body).toEqual({ refresh_token: "refresh-1" });
  expect(count(calls, "GET", "/me")).toBe(0);
});

test("a reload restores the session through /refresh and stores the new pair", async () => {
  sessionStorage.setItem(REFRESH_KEY, "refresh-old");
  const calls = fakeAuthService({
    "POST /refresh": () => json(200, pair("teacher", 2)),
    "GET /me": () => json(200, me()),
  });

  const user = await createSession().currentUser();

  expect(user.email).toBe("ana@uni.example");
  expect(calls[0].body).toEqual({ refresh_token: "refresh-old" });
  expect(calls[1].authorization).toBe("Bearer access-2");
  expect(sessionStorage.getItem(REFRESH_KEY)).toBe("refresh-2"); // refresh tokens work once
});

test("a restored session of a non-teacher is logged out", async () => {
  sessionStorage.setItem(REFRESH_KEY, "refresh-old");
  const calls = fakeAuthService({
    "POST /refresh": () => json(200, pair("student", 2)),
    "POST /logout": () => new Response(null, { status: 204 }),
  });

  await expect(createSession().currentUser()).rejects.toBeInstanceOf(WrongRoleError);
  expect(sessionStorage.length).toBe(0);
  expect(calls.find((c) => c.path === "/logout")?.body).toEqual({ refresh_token: "refresh-2" });
});

test("a failed refresh removes the stored token and is not retried", async () => {
  sessionStorage.setItem(REFRESH_KEY, "refresh-used");
  const calls = fakeAuthService({ "POST /refresh": () => problem(401) });

  await expect(createSession().currentUser()).rejects.toMatchObject({ status: 401 });
  expect(sessionStorage.getItem(REFRESH_KEY)).toBeNull();
  expect(count(calls, "POST", "/refresh")).toBe(1);
});

test("a network error keeps the stored token so a later reload can try again", async () => {
  sessionStorage.setItem(REFRESH_KEY, "refresh-old");
  vi.stubGlobal("fetch", () => Promise.reject(new TypeError("offline")));

  await expect(createSession().currentUser()).rejects.toMatchObject({ status: 0 });
  expect(sessionStorage.getItem(REFRESH_KEY)).toBe("refresh-old");
});

test("two parallel 401s trigger one refresh", async () => {
  let expired = false;
  const calls = fakeAuthService({
    "POST /login": () => json(200, pair("teacher", 1)),
    "POST /refresh": async () => {
      await new Promise((resolve) => setTimeout(resolve, 20));
      return json(200, pair("teacher", 2));
    },
    "GET /me": (call) =>
      expired && call.authorization === "Bearer access-1" ? problem(401) : json(200, me()),
  });
  const session = createSession();
  await session.signIn("ana@uni.example", "password-123");
  expired = true; // the 15 minutes are over: access-1 is no longer accepted

  const [a, b] = await Promise.all([session.currentUser(), session.currentUser()]);

  expect(a.email).toBe(b.email);
  expect(count(calls, "POST", "/refresh")).toBe(1);
  expect(sessionStorage.getItem(REFRESH_KEY)).toBe("refresh-2");
});

test("a second 401 after the refresh is an error, not a loop", async () => {
  sessionStorage.setItem(REFRESH_KEY, "refresh-1");
  const calls = fakeAuthService({
    "POST /refresh": () => json(200, pair("teacher", 2)),
    "GET /me": () => problem(401),
  });

  await expect(createSession().currentUser()).rejects.toBeInstanceOf(ApiError);
  expect(count(calls, "POST", "/refresh")).toBe(2); // the restore, one retry after the 401, stop
  expect(count(calls, "GET", "/me")).toBe(2);
});

test("logout calls /logout and clears the session even if the call fails", async () => {
  sessionStorage.setItem(REFRESH_KEY, "refresh-1");
  vi.stubGlobal("fetch", () => Promise.reject(new TypeError("offline")));

  await createSession().signOut();

  expect(sessionStorage.length).toBe(0);
});

test("logout sends the stored refresh token", async () => {
  sessionStorage.setItem(REFRESH_KEY, "refresh-1");
  const calls = fakeAuthService({ "POST /logout": () => new Response(null, { status: 204 }) });

  await createSession().signOut();

  expect(calls[0].body).toEqual({ refresh_token: "refresh-1" });
  expect(sessionStorage.getItem(REFRESH_KEY)).toBeNull();
});
