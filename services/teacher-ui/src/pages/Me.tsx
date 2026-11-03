import type { Me as User } from "../auth/types";
import { PORTAL } from "../portal";

interface Props {
  user: User;
  onLogout: () => void;
}

export default function Me({ user, onLogout }: Props) {
  return (
    <main className="card">
      <h1>{PORTAL.title}</h1>
      <p>
        Logged in as <strong>{user.email}</strong> · {user.role}
      </p>
      <button type="button" onClick={onLogout}>
        Log out
      </button>
    </main>
  );
}
