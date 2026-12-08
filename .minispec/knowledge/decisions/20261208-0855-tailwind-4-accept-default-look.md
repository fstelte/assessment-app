---
type: decision
id: 20261208-0855-tailwind-4-accept-default-look
date: 2026-12-08
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/static/css/tailwind.css
  - scaffold/static/css/app.css
  - scaffold/templates/
  - scaffold/apps/
tags: [ui, tailwind, upgrade]
participants: [Ferry Stelte, Claude]
---

# The Tailwind 4 upgrade accepts the v4 default look

## Context

Tailwind goes from 3.4.10 to 4.3.5. Version 4 gives some existing classes a
different result: `shadow-sm` (83 uses) is heavier, `backdrop-blur-sm` (4) is
stronger, and `outline-none` (232) no longer keeps an outline in high-contrast
mode.

## Options Considered

- A: Keep the current look by renaming classes in 60+ templates.
- B: Keep the current look with overrides in the CSS.
- **C: Accept the v4 look (chosen).**

## Decision

Templates keep their class names and take the v4 result. There is no mass rename
and there are no overrides that bring back v3 defaults.

`outline-none` also stays. Renaming it to `outline-hidden` was considered
separately, because it would keep the high-contrast outline, and was declined.

Removed classes and name clashes that break a page are still fixed.

## Consequences

### Positive
- ✅ Small diff, and class names mean what the Tailwind docs say.

### Negative
- ⚠️ Shadows, blur and focus outlines change slightly across the app.
- ⚠️ A visual difference is not automatically a bug, so regressions are harder to
  spot in review.
