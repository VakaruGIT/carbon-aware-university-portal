// "Enter demo" (README -> Demo mode): one step of the guided tour. Shared by every role UI; the
// steps themselves are per UI, in src/pages/demo.ts.

export interface DemoStep {
  /** Page to open first, e.g. "/attendance"; none: stay on the current page. */
  path?: string;
  /** CSS selector of the part to highlight; when it is not on the page, the box stands alone. */
  target?: string;
  title: string;
  /** One or two short sentences. */
  text: string;
}
