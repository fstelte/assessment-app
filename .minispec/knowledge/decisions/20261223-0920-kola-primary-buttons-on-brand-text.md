---
type: decision
id: 20261223-0920-kola-primary-buttons-on-brand-text
date: 2026-12-23
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/static/css/tailwind.css
tags: [ui, accessibility, contrast, kola]
participants: [Ferry Stelte, Claude]
---

# Primary buttons are Kola orange with dark-brown text

## Context

With the palette remap, `primary-600` becomes Kola brand orange. About 131
buttons use `bg-primary-600 text-white` (plus a few `indigo-600`, `blue-*`).
White on #e8762b is about 2.9:1, below the 4.5:1 the guide requires. The guide
says: never white text on `brand`; use `on-brand` (#2b1410).

## Options Considered

- **A: Bright brand orange plus one CSS rule that turns `text-white` into `on-brand` on
  brand-coloured backgrounds (chosen).**
- B: Map primary-600/700 to a dark burnt orange so white passes. Rejected: buttons
  would no longer be the Kola brand orange.

## Decision

- `primary-500/600/700` (and the remapped `indigo-600`, `blue-500/600/800` used
  with `text-white`) take brand / brand-hover values.
- One rule in `tailwind.css` sets `color: var(--on-brand)` for `.text-white`
  on those background classes. Templates are not changed.

## Consequences

### Positive
- ✅ Matches the guide's primary button exactly and passes contrast.
- ✅ No template edits.

### Negative
- ⚠️ `text-white` doesn't render white in those cases; this is documented in `docs/ui_styleguide.md`.
- ⚠️ Background classes added later and not covered by the selector will not get the fix.

## Related Decisions

- [[20261223-0900-kola-remap-palettes-not-templates]]
