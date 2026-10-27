// Shapes of the auth-service answers (services/auth-service/README.md -> API).

export type Role = "student" | "teacher" | "admin";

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
