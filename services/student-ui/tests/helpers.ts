import { vi } from "vitest";

import type { Me, Role, TokenPair } from "../src/auth/types";
import { PORTAL } from "../src/portal";
import { STORAGE_NAME } from "../src/auth/session";

/** The storage that keeps this UI's login, and the one it must never use (decision 040). */
export const store = (): Storage => window[STORAGE_NAME];
export const otherStore = (): Storage =>
  window[STORAGE_NAME === "localStorage" ? "sessionStorage" : "localStorage"];

export interface Call {
  method: string;
  path: string;
  body: unknown;
  authorization: string | null;
}

type Handler = (call: Call) => Response | Promise<Response>;

export function json(status: number, body: unknown): Response {
  const type = status >= 400 ? "application/problem+json" : "application/json";
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": type } });
}

export function problem(status: number, type = "unauthorized"): Response {
  return json(status, { type, title: "Error", status, detail: "Something is wrong." });
}

export function pair(role: Role, n = 1): TokenPair {
  return {
    access_token: `access-${n}`,
    refresh_token: `refresh-${n}`,
    token_type: "bearer",
    expires_in: 900,
    role,
  };
}

export function me(role: Role = PORTAL.role): Me {
  return { id: "u1", email: "ana@example.com", role, person_id: null };
}

/** Replaces fetch with a fake auth-service. Keys are "POST /login", "GET /me" … (without the
 * /api/auth prefix). Returns the list of calls, in order. */
export function fakeAuthService(handlers: Record<string, Handler>): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", async (url: string, init: RequestInit = {}) => {
    const path = url.replace(/^\/api\/auth/, "");
    const headers = new Headers(init.headers);
    const call: Call = {
      method: init.method ?? "GET",
      path,
      body: init.body ? JSON.parse(init.body as string) : null,
      authorization: headers.get("Authorization"),
    };
    calls.push(call);
    const handler = handlers[`${call.method} ${path}`];
    if (!handler) {
      throw new Error(`unexpected call ${call.method} ${path}`);
    }
    return handler(call);
  });
  return calls;
}

export const count = (calls: Call[], method: string, path: string): number =>
  calls.filter((c) => c.method === method && c.path === path).length;
