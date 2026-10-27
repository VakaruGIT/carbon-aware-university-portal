// The login session: tokens, refresh and the teacher-only rule (decision 022).
//
// - The access token lives only in memory. The refresh token lives in sessionStorage (never
//   localStorage): a reload keeps the login, closing the tab ends it.
// - A refresh token works once, so only one refresh runs at a time; parallel callers wait for
//   the same answer.
// - A valid login or refresh for a role other than `teacher` is undone at once (/logout).

import * as api from "./api";
import type { Me, Role, TokenPair } from "./types";

export const REFRESH_KEY = "teacher-ui.refresh_token";

const ALLOWED_ROLE: Role = "teacher";

/** The credentials are valid, but the account is not a teacher's. */
export class WrongRoleError extends Error {
  constructor(readonly role: Role) {
    super("This portal is for teachers.");
    this.name = "WrongRoleError";
  }
}

export function createSession(storage: Storage = sessionStorage) {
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

  async function acceptOnlyTeachers(pair: TokenPair): Promise<void> {
    if (pair.role === ALLOWED_ROLE) {
      return;
    }
    forget();
    await api.logout(pair.refresh_token).catch(() => undefined);
    throw new WrongRoleError(pair.role);
  }

  async function doRefresh(): Promise<TokenPair> {
    const stored = storage.getItem(REFRESH_KEY);
    if (stored === null) {
      throw new api.ApiError(401, "unauthorized", "Not logged in.");
    }
    let pair: TokenPair;
    try {
      pair = await api.refresh(stored);
    } catch (error) {
      if (error instanceof api.ApiError && error.status === 401) {
        forget(); // the token is used up or expired: it will never work again
      }
      throw error;
    }
    await acceptOnlyTeachers(pair);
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

  return {
    /** Log in. Throws ApiError (wrong credentials) or WrongRoleError. */
    async signIn(email: string, password: string): Promise<Me> {
      const pair = await api.login(email, password);
      await acceptOnlyTeachers(pair);
      remember(pair);
      return api.me(pair.access_token);
    },

    /** The logged-in teacher, restoring the session after a reload when there is a
     * refresh token. A 401 is retried once after a refresh; /login and /refresh never are. */
    async currentUser(): Promise<Me> {
      if (accessToken === null) {
        await refreshTokens();
      }
      try {
        return await api.me(accessToken!);
      } catch (error) {
        if (!(error instanceof api.ApiError) || error.status !== 401) {
          throw error;
        }
      }
      await refreshTokens();
      return api.me(accessToken!);
    },

    /** True when a refresh token is stored, so a reload may restore the session. */
    hasStoredSession(): boolean {
      return storage.getItem(REFRESH_KEY) !== null;
    },

    /** Log out. The local state is cleared even if the server cannot be reached. */
    async signOut(): Promise<void> {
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
