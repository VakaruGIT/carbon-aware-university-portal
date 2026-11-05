import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { PageProps } from "@/lib/pages";

import { PORTAL } from "../portal";

export default function Me({ user }: PageProps) {
  return (
    <>
      <h1 className="mb-6 text-2xl font-semibold">{PORTAL.title}</h1>
      <Card className="max-w-xl">
        <CardHeader>
          <CardTitle>Welcome</CardTitle>
          <CardDescription>More pages of the portal come here.</CardDescription>
        </CardHeader>
        <CardContent>
          <p>
            Logged in as <strong>{user.role}</strong>
          </p>
        </CardContent>
      </Card>
    </>
  );
}
