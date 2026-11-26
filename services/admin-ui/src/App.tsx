import { useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router";

import type { Me as User } from "./auth/types";
import { REFRESH_KEY, type Session, session as defaultSession } from "./auth/session";
import { ApiError } from "./auth/api";
import AppShell from "./components/AppShell";
import Login from "./components/Login";
import { describe } from "./messages";
import { NAV } from "./nav";
import { DEMO } from "./pages/demo";

type View = { kind: "loading" } | { kind: "login"; notice?: string } | { kind: "in"; user: User };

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
      .then((user) => !cancelled && setView({ kind: "in", user }))
      .catch(
        (error) => !cancelled && setView({ kind: "login", notice: noticeAfterRestore(error) }),
      );
    return () => {
      cancelled = true;
    };
  }, [session]);

  // Another tab of this device logged out (keepLogin "device", decision 040): end the login
  // here too. sessionStorage sends no such event across tabs, so per-tab UIs never get it.
  useEffect(() => {
    function onStorage(event: StorageEvent) {
      if (event.key === REFRESH_KEY && event.newValue === null) {
        void session.signOut().then(() => setView({ kind: "login" }));
      }
    }
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, [session]);

  if (view.kind === "loading") {
    return (
      <main className="grid min-h-screen place-items-center p-4 text-muted-foreground">
        <p>Loading…</p>
      </main>
    );
  }
  if (view.kind === "login") {
    return (
      <Login
        session={session}
        notice={view.notice}
        onSignedIn={(user) => setView({ kind: "in", user })}
      />
    );
  }
  const { user } = view;
  return (
    <BrowserRouter>
      <AppShell
        email={user.email}
        nav={NAV}
        demo={DEMO}
        onLogout={async () => {
          await session.signOut();
          setView({ kind: "login" });
        }}
      >
        <Routes>
          {NAV.map(({ path, page: Page }) => (
            <Route key={path} path={path} element={<Page user={user} session={session} />} />
          ))}
          {/* "/" and unknown paths: the first page of this UI */}
          <Route path="*" element={<Navigate to={NAV[0].path} replace />} />
        </Routes>
      </AppShell>
    </BrowserRouter>
  );
}
