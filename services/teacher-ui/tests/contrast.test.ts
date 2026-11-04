// Every text color of the design system is readable on its background: WCAG AA, 4.5:1
// (decision 034). Reads the real tokens from src/index.css, so a palette change is checked too.
import { readFileSync } from "node:fs";

// Read from disk: Vitest does not process CSS, so `index.css?raw` would be empty here.
const css = readFileSync("src/index.css", "utf-8"); // tests run from the UI folder

const tokens = Object.fromEntries(
  [...css.matchAll(/--([a-z-]+):\s*(#[0-9a-f]{6})\s*;/gi)].map(([, name, hex]) => [name, hex]),
);

/** Relative luminance of a #rrggbb color (WCAG 2.x). */
function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string): number {
  const [light, dark] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (light + 0.05) / (dark + 0.05);
}

// [text token, background token]: every pair a page may use (docs/design-system.md -> Colors).
const PAIRS: [string, string][] = [
  ["foreground", "background"],
  ["card-foreground", "card"],
  ["popover-foreground", "popover"],
  ["primary-foreground", "primary"],
  ["secondary-foreground", "secondary"],
  ["accent-foreground", "accent"],
  ["muted-foreground", "muted"],
  ["muted-foreground", "background"],
  ["muted-foreground", "card"],
  ["destructive-foreground", "destructive"],
  ["destructive", "background"],
  ["destructive", "card"],
  ["primary", "background"],
  ["primary", "card"],
  ["success", "background"],
  ["warning", "background"],
  ["plum", "background"],
];

test.each(PAIRS)("%s on %s reaches WCAG AA (4.5:1)", (text, background) => {
  expect(tokens[text], `--${text} missing in index.css`).toMatch(/^#/);
  expect(tokens[background], `--${background} missing in index.css`).toMatch(/^#/);
  expect(contrast(tokens[text], tokens[background])).toBeGreaterThanOrEqual(4.5);
});
