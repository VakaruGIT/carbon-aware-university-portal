import { useEffect, useState } from "react";

import type { Me as User } from "./auth/types";
import { type Session, session as defaultSession } from "./auth/session";
import { ApiError } from "./auth/api";
import { describe } from "./messages";
import Login from "./pages/Login";
import Me from "./pages/Me";

type View = { kind: "loading" } | { kind: "login"; notice?: string } | { kind: "me"; user: User };

/** After a reload an expired session just shows the login form; other failures say why. */
function noticeAfterRestore(error: unknown): string | undefined {
  const expired = error instanceof ApiError && error.status === 401;
  return expired ? undefined : describe(error);
}

export default function App({ session = defaultSession }: { session?: Session }) {
  const [view, setView] = useState<View>(
    session.hasStoredSession() ? { kind: "loading" } : { kind: "login" },
  );

  useEffect(() => {
    if (!session.hasStoredSession()) {
      return;
    }
    let cancelled = false; // React's StrictMode runs effects twice in development
    session
      .currentUser()
      .then((user) => !cancelled && setView({ kind: "me", user }))
      .catch(
        (error) => !cancelled && setView({ kind: "login", notice: noticeAfterRestore(error) }),
      );
    return () => {
      cancelled = true;
    };
  }, [session]);

  if (view.kind === "loading") {
    return (
      <main className="grid min-h-screen place-items-center p-4 text-muted-foreground">
        <p>Loading…</p>
      </main>
    );
  }
  if (view.kind === "me") {
    return (
      <Me
        user={view.user}
        onLogout={async () => {
          await session.signOut();
          setView({ kind: "login" });
        }}
      />
    );
  }
  return (
    <Login
      session={session}
      notice={view.notice}
      onSignedIn={(user) => setView({ kind: "me", user })}
    />
  );
}
