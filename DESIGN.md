# Light CAD Design System

> Shared visual specification for **Core** (`light-cad/web/`) and **Server** (`light-cad-server/web-viewer/`). Both surfaces remain pure vanilla HTML, CSS, and ES modules with zero build step and zero external CDN calls.

## Aesthetic World & Mode

**Precision Blueprint & Amber** — dark-first drafting-table instrument aesthetic with first-class light mode.
- **Operate mode** (catalog, 3D workbench, parameters, print tab, docs/admin/account): scannable fixed-rem scale, calm hierarchy, restrained color, familiar controls.
- **Read mode** (specifications, documentation): `72ch` max prose measure while tables and code blocks expand to container width.
- **Language**: All UI chrome, labels, controls, errors, and internal identifiers are in **English**.

---

## Color Tokens

Every text/background pair maintains **WCAG AA >= 4.5:1** (`>= 3:1` for large text and interactive UI boundaries). Never use translucent alpha colors as text or primary-button fills.

| Token | Role | Dark (default) | Light |
| --- | --- | --- | --- |
| `--bg` | App canvas | `#0d1117` | `#f4f6fa` |
| `--panel` | Cards, topbar, elevated surfaces | `#151b24` | `#ffffff` |
| `--surface-subtle` | Inputs, secondary strips, table headers | `#1c2432` | `#edf1f7` |
| `--surface-stage` | 3D viewport & wireframe render mat | `#0b0f16` | `#f8fafc` |
| `--ink` | Primary text | `#e8edf4` | `#111827` |
| `--muted` | Secondary text & placeholders | `#9aa7b8` | `#4b5563` |
| `--border` | Hairline structural dividers | `#283244` | `#d5dce6` |
| `--border-strong` | Interactive control borders & hover outlines | `#46556e` | `#8a99b0` |
| `--accent` | Primary CTA, active tab rule, focus ring | `#f59e0b` | `#f59e0b` |
| `--accent-hover` | Primary CTA hover | `#fbbf24` | `#d97706` |
| `--accent-ink` | Text on `--accent` | `#0d1117` | `#111827` |
| `--accent-text` | Amber text on surface | `#fbbf24` | `#b45309` |
| `--accent-soft` | Subtle tint for edited/active state | `rgba(245, 158, 11, 0.14)` | `rgba(217, 119, 6, 0.12)` |
| `--accent-border` | Border paired with `--accent-soft` | `rgba(245, 158, 11, 0.38)` | `rgba(217, 119, 6, 0.32)` |
| `--link` | Links & CAD reference text | `#60a5fa` | `#1d4ed8` |
| `--link-hover` | Link hover | `#93c5fd` | `#1e40af` |
| `--blueprint-soft` | Subtle tint for calibration/CAD tags | `rgba(96, 165, 250, 0.14)` | `rgba(29, 78, 216, 0.09)` |
| `--blueprint-border` | Border paired with `--blueprint-soft` | `rgba(96, 165, 250, 0.36)` | `rgba(29, 78, 216, 0.28)` |
| `--grid-line` | 24px blueprint drafting mat hairlines | `rgba(79, 139, 255, 0.11)` | `rgba(29, 78, 216, 0.07)` |
| `--ok` | Pass / validated / printed text | `#4ade80` | `#15803d` |
| `--ok-bg` | Pass surface tint | `rgba(74, 222, 128, 0.12)` | `#ecfdf3` |
| `--ok-border` | Pass border | `rgba(74, 222, 128, 0.32)` | `#86efac` |
| `--warn` | Warning / info / unvalidated drift | `#fbbf24` | `#b45309` |
| `--warn-bg` | Warning surface tint | `rgba(251, 191, 36, 0.12)` | `#fffbeb` |
| `--warn-border` | Warning border | `rgba(251, 191, 36, 0.34)` | `#fcd34d` |
| `--danger` | Error / destructive text | `#fca5a5` | `#b91c1c` |
| `--danger-solid` | Destructive button fill | `#ef4444` | `#b91c1c` |
| `--danger-ink` | Text on `--danger-solid` | `#0d1117` | `#ffffff` |
| `--danger-bg` | Error surface tint | `rgba(239, 68, 68, 0.14)` | `#fef2f2` |
| `--danger-border` | Error border | `rgba(248, 113, 113, 0.42)` | `#fca5a5` |
| `--dim` | Live 3D dimension callout overlay | `#fb7185` | `#be123c` |
| `--ghost` | Previous model / version ghost mesh | `#f59e0b` | `#d97706` |

Theme switching uses `document.documentElement.dataset.theme` (`"dark"` or `"light"`), persisted under `localStorage["light-cad-theme"]`. When unset, the stylesheet respects `prefers-color-scheme: light` and defaults to dark. The shared tactile sliding lamp switch (`.lc-lamp-switch`, `aria-pressed="true"` = **`On`** / dark mode with glowing amber bulb; `false` = **`Off`** / light mode) appears across both Core and Server topbars.

---

## Typography

Self-hosted under `fonts/` (SIL OFL licenses included):
- **Sans (`--font-sans`):** `"Archivo", system-ui, -apple-system, "Segoe UI", sans-serif` (`archivo-latin-wght-normal.woff2`, `OFL-archivo.txt`).
- **Mono (`--font-mono`):** `"JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace`. Strictly reserved for part slugs, file paths, parameter constants, code blocks, and numeric CAD measurements (`font-variant-numeric: tabular-nums`).

Fixed Operate scale:
- Base body: `0.9375rem` (`15px`), line-height `1.5`.
- `h1`: `1.625rem` (`26px`), weight `700`, tracking `-0.02em`.
- `h2`: `1.125rem` (`18px`), weight `650`, tracking `-0.015em`.
- `h3`: `0.95rem` (`15.2px`), weight `600`.
- Metadata / badges / hints: `0.75rem–0.82rem` (`12px–13.1px`), never smaller than `12px` for body badges.
- Prose cap: `.md p, .md ul, .md ol, .md blockquote, .lead` capped at `max-width: 72ch`.

---

## Shape, Elevation & Motion

- **Radii:** `--radius-sm: 6px` (buttons, inputs, badges, chips), `--radius-md: 10px` (cards, panels, dialogs inner), `--radius-lg: 12px` (dialogs, featured containers).
- **Shadows:** Offset + soft blur only (`--shadow-sm`, `--shadow-md`); never zero-offset neon halos.
- **Motion:** Functional state feedback only (`150–200ms cubic-bezier(0.2, 0.8, 0.2, 1)`). Respect `@media (prefers-reduced-motion: reduce)`.
- **Browser surfaces:** Theme `::selection`, `caret-color: var(--accent)`, thin scrollbars, `text-underline-offset: 0.18em`, global `:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }`, and explicit `::placeholder { color: var(--muted); opacity: 1; }`.

---

## Dark-Mat Wireframe Render Treatment

Monochrome black-on-white orthographic renders and card thumbnails must never slam harsh `#ffffff` boxes onto dark cards.
- Render containers (`.card-media`, `.renders-grid figure .render-frame`, `.gallery-stage`) use `--surface-stage` overlaid with a `24px × 24px` blueprint hairline grid (`--grid-line`).
- In **dark theme**, monochrome CAD renders apply:
  ```css
  filter: invert(1) hue-rotate(180deg) brightness(0.97) contrast(1.06);
  mix-blend-mode: screen;
  ```
  Pure white vanishes into `--surface-stage`, black CAD strokes become luminous, and colored callouts retain accurate hue.
- In **light theme**, monochrome CAD renders apply `mix-blend-mode: multiply;` (with `filter: none;`) so pure white backgrounds knock out transparently onto the light drafting grid while black and colored strokes stay crisp.
- **Never invert real photographs or full-color sketches** (mark them `.is-photo`, e.g., inside `References`). Keep them on neutral `--surface-subtle` mats (`.is-photo-frame`), never harsh white `#ffffff` slabs in dark mode.
- Provide a **`Paper background`** toggle (`.paper-bg`) on `Renders` and in the gallery lightbox so users can inspect white-paper exports directly when desired.
- **Three.js 3D viewport:** Dark background `#0b0f16` with subtle blueprint grid (`0x3b63a8` / `0x1d293e`, opacity `0.42`). Light background `#f8fafc` with crisp drafting grid (`0x94a3b8` / `0xdbe4f0`).

---

## Craft Floor & Accessibility

- **No raw emoji as UI icons:** Use consistent `12–16px` inline SVG icons (`stroke-width: 1.75`) or `6px` status dots inside semantic badges.
- **No colored `border-left > 1px` stripes** on cards, list items, blockquotes, or table rows. Express edited/current/selected/error states with subtle tinted backgrounds (`--accent-soft`, `--ok-bg`, `--danger-bg`), matching 1px borders, and crisp status pills.
- **Headings never skip levels** (`h1` -> `h2` -> `h3`; never jump from `h1` to `h3` inside `<details>`).
- **Touch targets:** Enforce `min-height: 44px; min-width: 44px;` on interactive controls under `@media (pointer: coarse)`, and `>= 28px` minimum hit area on desktop nav/back links.
- **Confirmations & Feedback:** Use native accessible `<dialog class="confirm-dialog">` instead of `window.confirm()`. Pair non-destructive trash actions with an inline **Undo** toast banner.
- **Parameter safety:** Display a modified-parameter badge (`N edited`) when values differ from script defaults. Disable `Slice` (which estimates defaults only) whenever parameters are edited, explaining why inline.
- **No silent errors:** Wrap HTTP/network errors in plain English recovery instructions with collapsible `<details class="error-detail">` technical logs.

---

## Projects & Fixed/Locked Parts

Core (`v0.2.0`) and Server share the same **Templates · Projects · Parts (`Editable` / `Fixed`)** hierarchy so calibrated configurations (such as per-lens stands) coexist safely alongside live parametric templates.

- **Local layout (Core Enfoque 2):**
  - Standalone templates remain unchanged at `projects/<slug>/part.py` (+ optional `meta.json`).
  - Project containers hold `projects/<project>/project.json` (with no top-level `def build(` script) and contain either template variants (`projects/<project>/<part>/variant.json`) or custom code-backed parts (`projects/<project>/<part>/part.py`).
  - Two-segment IDs (`<project>/<part>`) are URL-encoded with `encodeURIComponent` in hash links (`#/piece/<encoded>`) and mapped to `artifacts/versions/<project>__<part>/`.
- **Badges & iconography:**
  - **Fixed (`locked: true`):** `.badge.fixed` using `--accent-soft` / `--accent-text` / `--accent-border` paired with a `11px` inline SVG padlock (`.badge-lock-icon`, zero raw emoji).
  - **Editable (`locked: false`):** `.badge.editable` in `--surface-subtle` / `--muted` / `--border`.
  - **Project pill:** `.badge.project-pill` in `--blueprint-soft` / `--link` / `--blueprint-border`.
- **Locked parameter panel:** Renders open by default with a `.locked-banner` notice, read-only `.locked-params-table` (`Parameter | Value | Def.` in `tabular-nums`, highlighting modified rows in `--accent-text`), **`Duplicate as editable`**, and **`Unlock dimensions`** (guarded by native `<dialog class="confirm-dialog">`).
- **Dialogs:** `New project`, `Add from template` / `Save to project…`, and `Edit part` use native `<dialog class="modal-dialog">` shells with explicit labels, checkboxes, inline status feedback, and Esc/backdrop dismissal.
