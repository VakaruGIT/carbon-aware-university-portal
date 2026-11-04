# 034. Design system: RMO look, Tailwind v4 and shadcn/ui in the React UIs

- Status: Accepted
- Date: 2026-11-04
- Extends [decision 026](026-student-ui.md): the design files are shared files of the UI copies.

## Context

teacher-ui and student-ui have one small stylesheet (system font, a bordered card). The student
pages (timetable, courses) and the admin UI come next; without one look and one set of
components, each page and each UI would be styled differently. The portal also needs a name: the
university is **RMO University** (fictional), the product the **RMO University Portal**, a
carbon-aware university portal.

## Decision

- **Scope:** the React UIs (teacher-ui, student-ui, later admin-ui). The demo showcase page takes
  the colors and the font later (TODO); Grafana keeps its own theme.
- **Tools:** **Tailwind CSS v4** (configuration in CSS with `@theme`, official Vite plugin) and
  **shadcn/ui**: the source of each component is copied into `src/components/ui/` (Radix
  primitives, `class-variance-authority`, `clsx`, `tailwind-merge`). Only components a page uses
  are added. Versions pinned exactly, as every other dependency.
- **Shared by copy:** tokens, Tailwind setup, `src/components/ui/`, fonts and logos are identical in
  every UI; `deploy/tests/test_web_uis.py` already fails CI when a shared file differs (decision 026).
- **Light theme only.** No dark mode, no theme toggle.
- **Palette:** deep burgundy with plum undertones, as CSS variables (shadcn names):

  | Token                                    | Value                             | Use                                          |
  | ---------------------------------------- | --------------------------------- | -------------------------------------------- |
  | `--background` / `--foreground`          | `#FBF8FA` / `#2A1724`             | page, body text                              |
  | `--card` / `--card-foreground`           | `#FFFFFF` / `#2A1724`             | cards, dialogs                               |
  | `--primary` / `--primary-foreground`     | `#7A1F3D` / `#FFFFFF`             | main buttons, links, focus ring (burgundy)   |
  | `--secondary` / `--secondary-foreground` | `#F3E8F0` / `#4A1F42`             | second buttons, quiet surfaces               |
  | `--accent` / `--accent-foreground`       | `#EFE2EB` / `#4A1F42`             | hover and selected rows                      |
  | `--muted` / `--muted-foreground`         | `#F4EEF2` / `#6B5664`             | hints, captions, disabled                    |
  | `--destructive`                          | `#C2261F`                         | errors and delete; a clear red, not burgundy |
  | `--success` / `--warning`                | `#2E6B45` / `#8A5300`             | status text and badges                       |
  | `--plum`                                 | `#5E2A54`                         | brand second color: logo, small highlights   |
  | `--border` / `--input` / `--ring`        | `#E6DAE2` / `#E6DAE2` / `#7A1F3D` | lines, fields, focus                         |

  Every text and background pair reaches WCAG AA (4.5:1); the lowest is 5.5:1 (error text on
  the page). A test checks it.

- **Font:** Inter Variable, bundled with `@fontsource-variable/inter`, system font as fallback.
  Nothing is loaded from another origin, so the Content-Security-Policy (`default-src 'self'`)
  stays as it is.
- **Logo:** a monogram tile: burgundy rounded square, "RMO" in bold white sans, a short pink
  (`#E8B4C8`, logo only) underline. Favicon: the same tile without the underline, larger letters.
  Masters in `docs/design/`, copies in each UI's `public/`.
- **Layout:** login is a centered card (logo, "RMO University", "Student portal" / "Teacher
  portal"); after login a top bar (logo, name, e-mail, logout) and a content column of at most
  72 rem.
- **Documentation:** `docs/design-system.md` (tokens, rules, components, how to add one). No
  style-guide page in the UIs.

## Why

- **shadcn/ui, not a component library package (MUI, Chakra):** the components are our source
  files, styled by our tokens; nothing to override, and a bundle with only what we use.
- **Tailwind v4:** shadcn is built for it; configuration lives in one CSS file, which fits the
  copy rule (no extra config files to keep in step).
- **Copies, not a shared npm package:** every image is built from its own folder
  (`services/<name>`); a workspace package would change the Docker builds, the charts and CI.
  The copy test already keeps the UIs identical.
- **Light only:** one theme to design and test; the portal is used during the day.
- **Bundled font:** a CDN font would break the CSP and send every visit to a third party.

## Trade-offs

- Three copies of the same files (with admin-ui); every change is made in all of them (the test
  says when one is missed).
- More dependencies in the UIs (Tailwind, Radix, a few small helpers) and a larger bundle than
  today's plain CSS.
- No dark mode; adding it later means a second set of token values and its own contrast check.
- The logo is drawn by hand; its letters use the viewer's system sans font (an SVG in `<img>`
  cannot load Inter), so they look slightly different on Windows, macOS and Linux. Changing the
  logo later means changing only the SVG files.
