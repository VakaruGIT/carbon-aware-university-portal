// The steps of Enter demo in this UI (src/pages/demo.ts): short, and only on pages that exist.
import { NAV } from "../../src/nav";
import { DEMO } from "../../src/pages/demo";

test("the demo has steps, each with a short title and text", () => {
  expect(DEMO.length).toBeGreaterThan(1);
  for (const step of DEMO) {
    expect(step.title.length).toBeLessThanOrEqual(40);
    expect(step.text.length).toBeLessThanOrEqual(110);
  }
});

test("every page a step opens is a tab of this UI", () => {
  const paths = NAV.map((item) => item.path);
  for (const step of DEMO) {
    if (step.path) expect(paths).toContain(step.path);
  }
  expect(DEMO[0].path).toBeDefined(); // the demo starts on a known page
});
