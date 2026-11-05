import type * as React from "react";

import { cn } from "@/lib/utils";

// shadcn/ui Skeleton (decision 034): a gray placeholder while data loads.
function Skeleton({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="skeleton"
      className={cn("animate-pulse rounded-md bg-muted", className)}
      {...props}
    />
  );
}

export { Skeleton };
