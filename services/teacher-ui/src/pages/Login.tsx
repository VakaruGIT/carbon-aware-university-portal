import { type FormEvent, useState } from "react";

import type { Me } from "../auth/types";
import type { Session } from "../auth/session";
import { describe } from "../messages";
import { PORTAL } from "../portal";

interface Props {
  session: Session;
  /** A message to show above the form, e.g. why the user was logged out. */
  notice?: string;
  onSignedIn: (user: Me) => void;
}

export default function Login({ session, notice, onSignedIn }: Props) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onSignedIn(await session.signIn(email.trim(), password));
    } catch (failure) {
      setError(describe(failure));
      setPassword("");
    } finally {
      setBusy(false);
    }
  }

  const message = error ?? notice;

  return (
    <main className="card">
      <h1>{PORTAL.title}</h1>
      {message && <p role="alert">{message}</p>}
      <form onSubmit={submit}>
        <label>
          E-mail
          <input
            type="email"
            name="email"
            autoComplete="username"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
        </label>
        <label>
          Password
          <input
            type="password"
            name="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </label>
        <button type="submit" disabled={busy}>
          Log in
        </button>
      </form>
    </main>
  );
}
