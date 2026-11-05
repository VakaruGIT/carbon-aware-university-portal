import type { ReactNode } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";

import type { Loaded } from "./data";

/** Page title with an optional line under it. */
export function PageTitle({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="mb-6 grid gap-1">
      <h1 className="text-2xl font-semibold">{title}</h1>
      {children && <p className="text-sm text-muted-foreground">{children}</p>}
    </div>
  );
}

/** Everything but "ready": skeleton, error with retry, or a notice (decision 035). */
export function NotReady<T>({
  result,
  what,
  retry,
}: {
  result: Exclude<Loaded<T>, { state: "ready" }>;
  what: string;
  retry: () => void;
}) {
  if (result.state === "loading") {
    return (
      <div className="grid gap-3" aria-busy="true" aria-label="Loading">
        <Skeleton className="h-8 w-1/3" />
        <Skeleton className="h-40 w-full" />
        <Skeleton className="h-40 w-full" />
      </div>
    );
  }
  if (result.state === "error") {
    return (
      <Alert variant="destructive" className="max-w-xl">
        <AlertTitle>{what} not available</AlertTitle>
        <AlertDescription>
          <p>A service of the portal did not answer. Try again in a moment.</p>
          <Button variant="outline" size="sm" className="mt-3" onClick={retry}>
            Try again
          </Button>
        </AlertDescription>
      </Alert>
    );
  }
  const text =
    result.state === "no-programme"
      ? "You are not enrolled in a study programme yet. The student office adds you; then your courses and timetable appear here."
      : "Your login is not linked to a student record. Ask the student office to link it.";
  return (
    <Card className="max-w-xl">
      <CardHeader>
        <CardTitle>Nothing to show yet</CardTitle>
        <CardDescription>{text}</CardDescription>
      </CardHeader>
      <CardContent />
    </Card>
  );
}
