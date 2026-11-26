// "Enter demo" (README -> Demo mode): a short guided tour of this portal for a presentation.
// Each Next opens the step's page, highlights one part and explains it in a small box. Exit demo
// or Esc ends it; a presentation clicker (PageDown, right arrow) acts as Next. Shared by every
// role UI; the steps are per UI (src/pages/demo.ts).
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";

import { Button } from "@/components/ui/button";
import type { DemoStep } from "@/lib/demo";

/** Classes of the highlighted part: a ring, everything else dimmed. */
export const FOCUS = [
  "relative",
  "z-[60]",
  "rounded-md",
  "ring-4",
  "ring-primary",
  "shadow-[0_0_0_9999px_rgba(0,0,0,0.55)]",
];
const WAIT_TRIES = 20; // the part may appear after the page has loaded its data: 20 x 150 ms
const GAP = 12;

type Place = { top: number; left: number };

/** Under the part, or above it when there is no room; bottom right without a part. */
function placeBox(target: Element | null, box: HTMLElement): Place {
  const { width, height } = box.getBoundingClientRect();
  if (!target)
    return { top: window.innerHeight - height - 24, left: window.innerWidth - width - 24 };
  const rect = target.getBoundingClientRect();
  let top = rect.bottom + GAP;
  if (top + height > window.innerHeight) top = rect.top - height - GAP;
  if (top < GAP) top = window.innerHeight - height - GAP; // a tall part: keep the box on screen
  const left = Math.min(Math.max(GAP, rect.left), window.innerWidth - width - GAP);
  return { top, left };
}

export default function DemoTour({ steps }: { steps: DemoStep[] }) {
  const navigate = useNavigate();
  const [index, setIndex] = useState<number | null>(null);
  const [target, setTarget] = useState<Element | null>(null);
  const [place, setPlace] = useState<Place | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const step = index === null ? null : steps[index];
  const last = index === steps.length - 1;

  // Open the step's page, then wait for the part to highlight.
  useEffect(() => {
    setTarget(null); // also when the demo ends: the highlight goes with it
    if (!step) return;
    if (step.path && window.location.pathname !== step.path) navigate(step.path);
    if (!step.target) return;
    let tries = 0;
    const timer = window.setInterval(() => {
      const found = document.querySelector(step.target ?? "");
      tries += 1;
      if (found || tries >= WAIT_TRIES) {
        window.clearInterval(timer);
        setTarget(found);
      }
    }, 150);
    return () => window.clearInterval(timer);
  }, [step, navigate]);

  useEffect(() => {
    if (!target) return;
    target.classList.add(...FOCUS);
    target.scrollIntoView?.({ block: "center" });
    return () => target.classList.remove(...FOCUS);
  }, [target]);

  useLayoutEffect(() => {
    if (!step || !box.current) return;
    const update = () => box.current && setPlace(placeBox(target, box.current));
    update();
    window.addEventListener("resize", update);
    window.addEventListener("scroll", update, true);
    return () => {
      window.removeEventListener("resize", update);
      window.removeEventListener("scroll", update, true);
    };
  }, [step, target]);

  useEffect(() => {
    if (index === null) return;
    function onKey(event: KeyboardEvent) {
      const typing = (event.target as HTMLElement | null)?.closest?.("input, textarea, select");
      if (event.key === "Escape") setIndex(null);
      else if (!typing && (event.key === "PageDown" || event.key === "ArrowRight"))
        setIndex((i) => (i === null || i >= steps.length - 1 ? null : i + 1));
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [index, steps.length]);

  if (steps.length === 0) return null;
  if (!step) {
    return (
      <Button variant="outline" size="sm" onClick={() => setIndex(0)}>
        Enter demo
      </Button>
    );
  }
  return (
    <div
      ref={box}
      role="dialog"
      aria-label="Demo"
      className="fixed z-[70] w-80 rounded-lg border border-primary bg-card p-4 text-card-foreground shadow-xl"
      style={place ?? { visibility: "hidden" }}
    >
      <p className="text-xs text-muted-foreground">
        {(index ?? 0) + 1} of {steps.length}
      </p>
      <h3 className="font-semibold">{step.title}</h3>
      <p className="text-sm">{step.text}</p>
      <div className="mt-3 flex justify-end gap-2">
        <Button variant="outline" size="sm" onClick={() => setIndex(null)}>
          Exit demo
        </Button>
        <Button size="sm" onClick={() => setIndex(last ? null : (index ?? 0) + 1)}>
          {last ? "Finish" : "Next"}
        </Button>
      </div>
    </div>
  );
}
