import { cn } from "@/lib/utils";

import { PORTAL } from "../portal";

/** Logo, "RMO University" and the portal name (docs/design-system.md -> Brand). */
export default function Brand({ size = "sm" }: { size?: "sm" | "lg" }) {
  const large = size === "lg";
  return (
    <div className={cn("flex items-center gap-3", large && "flex-col gap-4 text-center")}>
      <img src="/logo.svg" alt="" className={large ? "size-16" : "size-8"} />
      <div className="grid gap-0.5">
        <span className={cn("font-semibold leading-tight", large ? "text-xl" : "text-base")}>
          RMO University
        </span>
        <span className="text-sm text-muted-foreground">{PORTAL.title}</span>
      </div>
    </div>
  );
}
