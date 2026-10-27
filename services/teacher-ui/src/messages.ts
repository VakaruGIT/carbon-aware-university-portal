import { ApiError } from "./auth/api";
import { WrongRoleError } from "./auth/session";

/** The text shown to the teacher for a failed login or a failed restore. */
export function describe(error: unknown): string {
  if (error instanceof WrongRoleError) {
    return error.message;
  }
  if (error instanceof ApiError && error.status === 401) {
    return "Wrong e-mail or password.";
  }
  if (error instanceof ApiError && error.status === 0) {
    return "The server is not reachable. Try again later.";
  }
  return "Something went wrong. Try again later.";
}
