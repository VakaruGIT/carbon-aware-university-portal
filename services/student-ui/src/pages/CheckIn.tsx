// Check-in tab (decision 040). The QR on the teacher's screen holds a link to this page with
// `?code=`: a logged-in student is checked in at once; a logged-out one sees the login first and
// is checked in right after it (the app comes back to this URL). Without a code: the last
// check-ins of this student (own rows only, decision 036).
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { PageProps } from "@/lib/pages";

import { ApiError } from "../auth/api";
import { PageTitle } from "./states";

interface CheckInRow {
  id: string;
  session_id: string;
  checked_at: string;
}

type Outcome = { kind: "sending" } | { kind: "ok"; at: string } | { kind: "refused"; type: string };

/** What each answer of attendance-service means for the student (decision 038). */
const REFUSALS: Record<string, { title: string; text: string; good?: boolean }> = {
  invalid_code: {
    title: "The code changed",
    text: "Scan the code on the screen again.",
  },
  session_closed: {
    title: "This check-in is closed",
    text: "Ask your teacher if it should still be open.",
  },
  not_on_roster: {
    title: "You are not on the list of this class",
    text: "Only students enrolled in the course when the check-in started can check in.",
  },
  already_checked_in: {
    title: "You are already checked in",
    text: "Nothing else to do.",
    good: true,
  },
  unauthorized: {
    title: "Your login has ended",
    text: "Reload the page, log in, then scan the code on the screen again.",
  },
  forbidden: {
    title: "This login cannot check in",
    text: "Only a student login linked to a student record can check in.",
  },
};
const UNAVAILABLE = {
  title: "Check-in not sent",
  text: "A service of the portal did not answer. Scan the code on the screen again.",
};

const when = (iso: string) =>
  new Date(iso).toLocaleString("en-GB", {
    weekday: "short",
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });

export default function CheckIn({ session }: PageProps) {
  const [params, setParams] = useSearchParams();
  const code = params.get("code");
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const [history, setHistory] = useState<CheckInRow[] | null>(null);
  const [historyFailed, setHistoryFailed] = useState(false);
  const [round, setRound] = useState(0); // reload the history after a check-in
  const sent = useRef<string | null>(null);

  useEffect(() => {
    // StrictMode runs effects twice in development: send each code once.
    if (!code || sent.current === code) return;
    sent.current = code;
    setOutcome({ kind: "sending" });
    setParams({}, { replace: true }); // a reload must not send the old code again
    session
      .postJson<CheckInRow>("/api/attendance/check-ins", { code })
      .then((row) => setOutcome({ kind: "ok", at: row.checked_at }))
      .catch((error: unknown) =>
        setOutcome({
          kind: "refused",
          type: error instanceof ApiError ? error.type : "network_error",
        }),
      )
      .finally(() => setRound((n) => n + 1));
  }, [code, session, setParams]);

  useEffect(() => {
    let cancelled = false;
    session
      .getJson<{ items: CheckInRow[] }>("/api/attendance/check-ins?limit=10")
      .then((page) => !cancelled && (setHistory(page.items), setHistoryFailed(false)))
      .catch(() => !cancelled && setHistoryFailed(true));
    return () => {
      cancelled = true;
    };
  }, [session, round]);

  return (
    <>
      <PageTitle title="Check-in">
        Scan the QR code on the teacher's screen with your phone camera.
      </PageTitle>
      <div className="grid max-w-xl gap-6">
        <Result outcome={outcome} />
        <Card>
          <CardHeader>
            <CardTitle>Your last check-ins</CardTitle>
            <CardDescription>Newest first.</CardDescription>
          </CardHeader>
          <CardContent>
            {historyFailed ? (
              <p className="text-sm text-muted-foreground">Not available right now.</p>
            ) : history === null ? (
              <p className="text-sm text-muted-foreground">Loading…</p>
            ) : history.length === 0 ? (
              <p className="text-sm text-muted-foreground">No check-ins yet.</p>
            ) : (
              <ul className="grid gap-1 text-sm" aria-label="Your last check-ins">
                {history.map((row) => (
                  <li key={row.id}>{when(row.checked_at)}</li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>
    </>
  );
}

function Result({ outcome }: { outcome: Outcome | null }) {
  if (outcome === null) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Ready</CardTitle>
          <CardDescription>
            Your camera opens the code's link here and checks you in. You stay logged in on this
            device, so the next scan works at once.
          </CardDescription>
        </CardHeader>
        <CardContent />
      </Card>
    );
  }
  if (outcome.kind === "sending") {
    return <p aria-live="polite">Checking you in…</p>;
  }
  if (outcome.kind === "ok") {
    return (
      <Alert aria-live="polite">
        <AlertTitle>You are checked in</AlertTitle>
        <AlertDescription>{when(outcome.at)}</AlertDescription>
      </Alert>
    );
  }
  const message = REFUSALS[outcome.type] ?? UNAVAILABLE;
  return (
    <Alert variant={message.good ? "default" : "destructive"} aria-live="polite">
      <AlertTitle>{message.title}</AlertTitle>
      <AlertDescription>{message.text}</AlertDescription>
    </Alert>
  );
}
