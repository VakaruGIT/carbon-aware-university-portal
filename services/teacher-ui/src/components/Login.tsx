import { type FormEvent, useState } from "react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

import type { Me } from "../auth/types";
import type { Session } from "../auth/session";
import Brand from "./Brand";
import { describe } from "../messages";

interface Props {
  session: Session;
  /** A message to show above the form, e.g. why the user was logged out. */
  notice?: string;
  onSignedIn: (user: Me) => void;
}

/** `?email=` fills in the e-mail: `make demo` opens each UI with the login to use. */
const emailFromAddress = () => new URLSearchParams(window.location.search).get("email") ?? "";

export default function Login({ session, notice, onSignedIn }: Props) {
  const [email, setEmail] = useState(emailFromAddress);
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
    <main className="grid min-h-screen place-items-center p-4">
      <Card className="w-full max-w-sm">
        <CardHeader className="justify-items-center">
          <h1 className="sr-only">Log in</h1>
          <Brand size="lg" />
        </CardHeader>
        <CardContent>
          <form onSubmit={submit} className="grid gap-4">
            {message && <Alert variant="destructive">{message}</Alert>}
            <div className="grid gap-2">
              <Label htmlFor="email">E-mail</Label>
              <Input
                id="email"
                type="email"
                name="email"
                autoComplete="username"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
              />
            </div>
            <div className="grid gap-2">
              <Label htmlFor="password">Password</Label>
              <Input
                id="password"
                type="password"
                name="password"
                autoComplete="current-password"
                required
                autoFocus={email !== ""}
                value={password}
                onChange={(event) => setPassword(event.target.value)}
              />
            </div>
            <Button type="submit" disabled={busy} className="w-full">
              Log in
            </Button>
          </form>
        </CardContent>
      </Card>
    </main>
  );
}
