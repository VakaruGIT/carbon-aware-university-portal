// The login session: tokens, refresh and the one-role rule (decisions 022, 026).
//
// - The access token lives only in memory. The refresh token lives in sessionStorage (closing
//   the tab ends the login) or, when portal.ts says keepLogin "device", in localStorage (the
//   login also holds in new tabs, decision 040). A reload keeps the login either way.
// - A refresh token works once, so only one refresh runs at a time; parallel callers wait for
//   the same answer.
// - A valid login or refresh for a role other than `PORTAL.role` is undone at once (/logout).

import * as api from "./api";
import type { Me, Role, TokenPair } from "./types";
import { PORTAL } from "../portal";

export const REFRESH_KEY = PORTAL.storageKey;

/** The Web Storage that keeps the refresh token in this UI (decision 040). */
export const STORAGE_NAME = PORTAL.keepLogin === "device" ? "localStorage" : "sessionStorage";

/** What the session needs from a storage; sessionStorage and localStorage fit. */
export interface TokenStore {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

/** The UI's Web Storage, or a plain in-memory store when the browser blocks site storage (the
 * session then lasts until the page is reloaded instead of crashing the app). */
export function browserStore(): TokenStore {
  try {
    const store = window[STORAGE_NAME];
    store.getItem(REFRESH_KEY);
    return store;
  } catch {
    const memory = new Map<string, string>();
    return {
      getItem: (key) => memory.get(key) ?? null,
      setItem: (key, value) => void memory.set(key, value),
      removeItem: (key) => void memory.delete(key),
    };
  }
}

/** The credentials are valid, but the account has another role than this portal's. */
export class WrongRoleError extends Error {
  constructor(readonly role: Role) {
    super(PORTAL.deniedText);
    this.name = "WrongRoleError";
  }
}

export function createSession(storage: TokenStore = browserStore()) {
  let accessToken: string | null = null;
  let refreshing: Promise<TokenPair> | null = null;

  function remember(pair: TokenPair): void {
    accessToken = pair.access_token;
    storage.setItem(REFRESH_KEY, pair.refresh_token);
  }

  function forget(): void {
    accessToken = null;
    storage.removeItem(REFRESH_KEY);
  }

  async function acceptOnlyPortalRole(pair: TokenPair): Promise<void> {
    if (pair.role === PORTAL.role) {
      return;
    }
    forget();
    await api.logout(pair.refresh_token).catch(() => undefined);
    throw new WrongRoleError(pair.role);
  }

  async function doRefresh(retried = false): Promise<TokenPair> {
    const stored = storage.getItem(REFRESH_KEY);
    if (stored === null) {
      throw new api.ApiError(401, "unauthorized", "Not logged in.");
    }
    let pair: TokenPair;
    try {
      pair = await api.refresh(stored);
    } catch (error) {
      if (error instanceof api.ApiError && error.status === 401) {
        const now = storage.getItem(REFRESH_KEY);
        if (now !== null && now !== stored && !retried) {
          // Another tab of this device rotated the token meanwhile (keepLogin "device"): use
          // the new one instead of logging both tabs out.
          return doRefresh(true);
        }
        if (now === stored) {
          forget(); // the token is used up or expired: it will never work again
        }
      }
      throw error;
    }
    await acceptOnlyPortalRole(pair);
    remember(pair);
    return pair;
  }

  /** One refresh at a time: callers that arrive meanwhile get the same answer. */
  function refreshTokens(): Promise<TokenPair> {
    refreshing ??= doRefresh().finally(() => {
      refreshing = null;
    });
    return refreshing;
  }

  /** Run `call` with the access token; on a 401 refresh once and run it again. */
  async function withToken<T>(call: (token: string) => Promise<T>): Promise<T> {
    if (accessToken === null) {
      await refreshTokens();
    }
    const used = accessToken!;
    try {
      return await call(used);
    } catch (error) {
      if (!(error instanceof api.ApiError) || error.status !== 401) {
        throw error;
      }
    }
    // Another call may have refreshed while this one was in flight: then its new token is
    // simply used; refreshing again would waste a rotation.
    if (accessToken === used) {
      await refreshTokens();
    }
    if (accessToken === null) {
      throw new api.ApiError(401, "unauthorized", "Not logged in."); // logged out meanwhile
    }
    return call(accessToken);
  }

  return {
    /** Log in. Throws ApiError (wrong credentials) or WrongRoleError. */
    async signIn(email: string, password: string): Promise<Me> {
      const pair = await api.login(email, password);
      await acceptOnlyPortalRole(pair);
      remember(pair);
      try {
        return await api.me(pair.access_token);
      } catch {
        // Logged in but the profile cannot be read: do not leave a half session behind.
        forget();
        await api.logout(pair.refresh_token).catch(() => undefined);
        throw new api.ApiError(502, "profile_unavailable", "The profile could not be loaded.");
      }
    },

    /** The logged-in user, restoring the session after a reload when there is a
     * refresh token. A 401 is retried once after a refresh; /login and /refresh never are. */
    currentUser(): Promise<Me> {
      return withToken(api.me);
    },

    /** GET a public API (`/api/curriculum/...`) as the logged-in user, same 401 handling. */
    getJson<T>(path: string): Promise<T> {
      return withToken((token) => api.getJson<T>(path, token));
    },

    /** POST a JSON body to a public API (`/api/attendance/...`) as the logged-in user, same 401
     * handling (decision 039). */
    postJson<T>(path: string, body: unknown): Promise<T> {
      return withToken((token) => api.postJson<T>(path, body, token));
    },

    /** PATCH or DELETE as the logged-in user (decision 046), with the same refresh on a 401. */
    sendJson<T>(method: "PATCH" | "DELETE", path: string, body?: unknown): Promise<T> {
      return withToken((token) => api.sendJson<T>(method, path, body, token));
    },

    /** True when a refresh token is stored, so a reload may restore the session. */
    hasStoredSession(): boolean {
      return storage.getItem(REFRESH_KEY) !== null;
    },

    /** Log out. The local state is cleared even if the server cannot be reached. */
    async signOut(): Promise<void> {
      // A refresh still running would store a new token after the logout.
      await refreshing?.catch(() => undefined);
      const stored = storage.getItem(REFRESH_KEY);
      forget();
      if (stored !== null) {
        await api.logout(stored).catch(() => undefined);
      }
    },
  };
}

export type Session = ReturnType<typeof createSession>;

export const session = createSession();
