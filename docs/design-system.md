# Design system — RMO University Portal

The look of the React UIs (teacher-ui, student-ui, later admin-ui). Decision:
[034](decisions/034-design-system.md). **RMO University** is the (fictional) university the portal
is built for; the product is the **RMO University Portal**.

## Brand

| Item    | File                                            | Use                                               |
| ------- | ----------------------------------------------- | ------------------------------------------------- |
| Logo    | [`docs/design/logo.svg`](design/logo.svg)       | login card, top bar (32 px and more)              |
| Favicon | [`docs/design/favicon.svg`](design/favicon.svg) | browser tab (16 px): no underline, larger letters |

A monogram tile: burgundy rounded square, "RMO" in bold white sans, a short pink underline
(`#E8B4C8`, used only in the logo). The letters use the viewer's system sans font, because an SVG
in `<img>` cannot load Inter. Each UI has copies in `public/`; change the master here, then copy
it to every UI.

Name as text: **RMO University** (title), with the portal under it in muted text ("Student
portal", "Teacher portal", "Admin portal").

## Colors

Light theme only. Tokens are CSS variables with shadcn names, set in each UI's `src/index.css`
(`@theme`); components use them through Tailwind classes (`bg-primary`, `text-muted-foreground`
…), **never raw hex values**.

| Token                                    | Value                             | Use                                                                |
| ---------------------------------------- | --------------------------------- | ------------------------------------------------------------------ |
| `--background` / `--foreground`          | `#FBF8FA` / `#2A1724`             | page, body text                                                    |
| `--card` / `--card-foreground`           | `#FFFFFF` / `#2A1724`             | cards, dialogs                                                     |
| `--primary` / `--primary-foreground`     | `#7A1F3D` / `#FFFFFF`             | burgundy: the one main action of a screen, links, focus ring       |
| `--secondary` / `--secondary-foreground` | `#F3E8F0` / `#4A1F42`             | other buttons, quiet surfaces                                      |
| `--accent` / `--accent-foreground`       | `#EFE2EB` / `#4A1F42`             | hover, selected row or tab                                         |
| `--muted` / `--muted-foreground`         | `#F4EEF2` / `#6B5664`             | captions, hints, empty states, disabled                            |
| `--destructive`                          | `#C2261F`                         | errors, delete: a clear red, so an error never looks like a button |
| `--success` / `--warning`                | `#2E6B45` / `#8A5300`             | status text and badges                                             |
| `--plum`                                 | `#5E2A54`                         | brand second color: logo, small highlights; not for buttons        |
| `--border` / `--input` / `--ring`        | `#E6DAE2` / `#E6DAE2` / `#7A1F3D` | lines, field borders, focus outline                                |

Contrast: every text color on its background reaches WCAG AA (4.5:1); the lowest is error text on
the page, 5.5:1. `tests/contrast.test.ts` in each UI checks it; a new pair is added there.

## Type, space, shape

- **Font:** Inter Variable (`@fontsource-variable/inter`, bundled), fallback `system-ui,
sans-serif`. Body 16 px; page title `text-2xl font-semibold`; section title `text-lg
font-semibold`; captions `text-sm text-muted-foreground`.
- **Spacing:** Tailwind's 4 px scale; inside a card `p-6`, between fields `gap-4`, between
  sections `gap-8`.
- **Radius:** `--radius: 0.5rem` (shadcn default); cards `rounded-xl`, buttons and fields
  `rounded-md`.
- **Shadows:** cards `shadow-sm` only; nothing floats unless it is a menu or dialog.

## Layout

- **Login:** a centered card, max 24 rem: logo, "RMO University", the portal name, the form.
- **After login:** a top bar (logo + "RMO University" + portal name on the left, the
  user's e-mail and **Log out** on the right) and the page in a centered column, max 72 rem
  (`max-w-6xl`), `px-4` on small screens.
- One primary button per screen; other actions are secondary or ghost buttons.

## Components

shadcn/ui: each component's source is in `src/components/ui/` (ours to read and change), built
on Radix. In use:

| Component | Used for                                                 |
| --------- | -------------------------------------------------------- |
| `Button`  | actions (`default`, `secondary`, `ghost`, `destructive`) |
| `Input`   | text and password fields                                 |
| `Label`   | field labels                                             |
| `Card`    | login card, page sections                                |
| `Alert`   | errors and notices (`destructive` for errors)            |

Our own, built from these: `components/Brand.tsx` (logo, name, portal name; `size="lg"` on the
login card) and `components/AppShell.tsx` (top bar and content column of every page after login).

**Add a component** (only when a page needs it):

1. In one UI: `npx shadcn@<pinned version> add <component>`; check the generated file uses the
   tokens (no raw colors).
2. Copy the file to the same path in every other UI (the copy test fails otherwise).
3. Add any new npm dependency with the same exact version in every UI
   (`npm install <pkg>@<version>`).
4. Add it to the table above.

## Rules

- No raw hex values or Tailwind palette colors (`bg-red-600`) in pages: tokens only.
- Errors: `Alert` with `variant="destructive"`, text that says what to do next.
- Every field has a `Label`; focus is always visible (`--ring`).
- Do not add a font, icon set or CSS file from another origin: the CSP allows only the UI's own
  files.
