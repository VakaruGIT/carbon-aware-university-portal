// Calls to auth-service through the UI's own origin: nginx (or the Vite dev server) forwards
// /api/auth/<name> to auth-service (decision 022).

import type { Me, TokenPair } from "./types";

const BASE = "/api/auth";

/** An error answer of auth-service (problem+json), or `status` 0 when it was not reachable. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly type: string,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init: RequestInit, base = BASE): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${base}${path}`, init);
  } catch {
    throw new ApiError(0, "network_error", "The server is not reachable.");
  }
  if (response.status === 204 && path === "/logout") {
    return undefined as T; // the only route that answers without a body
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(
      response.status,
      body?.type ?? "http_error",
      body?.detail ?? response.statusText,
    );
  }
  if (body === null || typeof body !== "object") {
    // A 2xx that is not JSON (a proxy error page, an empty answer) is not an auth-service answer.
    throw new ApiError(response.status, "bad_response", "The server sent an unexpected answer.");
  }
  return body as T;
}

function post<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function login(email: string, password: string): Promise<TokenPair> {
  return post("/login", { email, password });
}

export function refresh(refreshToken: string): Promise<TokenPair> {
  return post("/refresh", { refresh_token: refreshToken });
}

export function logout(refreshToken: string): Promise<void> {
  return post("/logout", { refresh_token: refreshToken });
}

/** GET any public API through the gateway (`/api/curriculum/...`, decision 035) with a token.
 * Same errors as the auth calls: ApiError with the status, 0 when not reachable. */
export function getJson<T>(path: string, accessToken: string): Promise<T> {
  return request(path, { headers: { Authorization: `Bearer ${accessToken}` } }, "");
}

/** POST a JSON body to a public API through the gateway (`/api/attendance/...`, decision 039)
 * with a token. Same errors as getJson. */
export function postJson<T>(path: string, body: unknown, accessToken: string): Promise<T> {
  return request(
    path,
    {
      method: "POST",
      headers: { Authorization: `Bearer ${accessToken}`, "Content-Type": "application/json" },
      body: JSON.stringify(body),
    },
    "",
  );
}

export function me(accessToken: string): Promise<Me> {
  return request("/me", { headers: { Authorization: `Bearer ${accessToken}` } });
}
