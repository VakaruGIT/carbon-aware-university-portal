// Data of the Users page (decisions 043, 046): the logins of auth-service, listed, created,
// changed and deleted through the gateway as the logged-in admin, on the admin host only.
import { ApiError } from "../auth/api";
import { ROLES, type Role } from "../auth/types";
import type { PageProps } from "../lib/pages";

type Api = PageProps["session"];

export const PAGE_SIZE = 50;
export const MIN_PASSWORD = 10; // the auth-service rule (decision 019)
export { ROLES };

export interface User {
  id: string;
  email: string;
  role: Role;
  person_id: string | null;
  created_at: string;
}

export interface UserPage {
  items: User[];
  total: number;
}

export interface NewUser {
  email: string;
  password: string;
  role: Role;
  person_id: string | null;
}

/** One page of logins: `role` filters (null: all roles), `offset` pages. */
export function loadUsers(api: Api, role: Role | null, offset: number): Promise<UserPage> {
  const query = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(offset) });
  if (role) query.set("role", role);
  return api.getJson<UserPage>(`/api/auth/users?${query}`);
}

export function createUser(api: Api, user: NewUser): Promise<User> {
  return api.postJson<User>("/api/auth/users", user);
}

/** What an edit may change; a password only when one is typed (decision 046). */
export interface UserChange {
  email?: string;
  role?: Role;
  password?: string;
  person_id?: string | null;
}

export function changeUser(api: Api, id: string, change: UserChange): Promise<User> {
  return api.sendJson<User>("PATCH", `/api/auth/users/${encodeURIComponent(id)}`, change);
}

export function deleteUser(api: Api, id: string): Promise<void> {
  return api.sendJson<void>("DELETE", `/api/auth/users/${encodeURIComponent(id)}`);
}

/** The text shown when changing or deleting a login fails. */
export function changeError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.type === "last_admin")
      return "The last admin cannot be deleted or lose the admin role.";
    if (error.type === "email_taken") return "A login with this e-mail already exists.";
    if (error.status === 404) return "This login does not exist any more. Reload the list.";
    if (error.status === 422)
      return `Check the fields: a valid e-mail, a password of at least ${MIN_PASSWORD} characters, and a person id in UUID form or empty.`;
  }
  return "The change could not be saved. Try again in a moment.";
}

/** The text shown when creating a login fails. */
export function createError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.type === "email_taken") return "A login with this e-mail already exists.";
    if (error.status === 422)
      return `Check the fields: a valid e-mail, a password of at least ${MIN_PASSWORD} characters, and a person id in UUID form or empty.`;
  }
  return "The login could not be created. Try again in a moment.";
}
