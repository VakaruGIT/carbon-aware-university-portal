// Shapes of the auth-service answers (services/auth-service/README.md -> API).

export const ROLES = ["student", "teacher", "admin"] as const;
export type Role = (typeof ROLES)[number];

/** Where a UI keeps the login (decision 040): this tab only, or this device until "Log out". */
export type KeepLogin = "tab" | "device";

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  role: Role;
}

export interface Me {
  id: string;
  email: string;
  role: Role;
  person_id: string | null;
}
