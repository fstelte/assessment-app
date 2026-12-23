---
type: decision
id: 20261223-0900-kola-remap-palettes-not-templates
date: 2026-12-23
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/static/css/tailwind.css
  - scaffold/static/css/app.css
tags: [ui, tailwind, branding, kola]
participants: [Ferry Stelte, Claude]
---

# Kola colours come from remapped palettes, not rewritten templates

## Context

The Kola style guide ships `kola-theme.css` for Tailwind 4. It resets every
default colour, text size, radius and shadow (`--color-*: initial`) so that only
Kola tokens (`bg-surface`, `text-ink`, `bg-brand`, ...) produce classes.

The app uses about 3,150 default-palette classes (`bg-slate-800`,
`text-red-200`, `primary-600`, ...) in 125 templates plus Python and JS. Importing
the theme as written would leave most of the UI uncoloured.

## Options Considered

- **A: Remap the palettes the app already uses to Kola colours in `@theme` (chosen).**
- B: Full migration: use the theme as written and rewrite every template to Kola
  tokens. Rejected: large diff touching all templates, high regression risk.
- C: Brand only (name, logo, fonts), keep slate/indigo. Rejected: the app would
  not look like Kola.
- D: Remap now and also expose Kola token classes for gradual migration.
  Not chosen for now.

## Decision

- Kola's CSS variables (`--page`, `--surface`, `--ink`, `--brand`, ...) and
  self-hosted fonts are loaded.
- The Tailwind palettes the templates use are redefined in `@theme` to
  Kola-derived values: neutrals (slate, gray, surface) to Kola's brown/lila
  neutrals, primary/indigo/accent to brand orange, and red/amber/yellow/green/
  emerald/blue/sky to Kola's danger/warning/success/info colours.
- The app's own semantic variables (`--color-bg`, `--color-card`,
  `--color-text`, `--color-accent`, ...) map to Kola tokens.
- Default text sizes, radii and shadows are **not** reset; only colours and
  fonts change.
- Templates are not rewritten.

## Consequences

### Positive
- ✅ The whole app takes the Kola look with changes in a couple of CSS files.
- ✅ No template churn, so the diff is easy to review.

### Negative
- ⚠️ Class names lie: `bg-indigo-600` renders orange. Readers must know about the remap.
- ⚠️ Contrast is close to the guide but not guaranteed for every shade/opacity
  combination the templates use; problem spots are fixed one by one.
- ⚠️ Rules in the guide that depend on Kola token classes (no stray colours, `text-on-brand`
  on orange) are not enforced.

## Related Decisions

- [[20261208-0856-tailwind-4-config-in-css]]
- [[20261208-0855-tailwind-4-accept-default-look]]
