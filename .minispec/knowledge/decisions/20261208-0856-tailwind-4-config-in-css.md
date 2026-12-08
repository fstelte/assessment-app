---
type: decision
id: 20261208-0856-tailwind-4-config-in-css
date: 2026-12-08
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/static/css/tailwind.css
  - tailwind.config.cjs
tags: [ui, tailwind, upgrade, build]
participants: [Ferry Stelte, Claude]
---

# The Tailwind config moves into tailwind.css

## Context

Tailwind 4 is configured in CSS. It can still load a v3 config through `@config`.
A trial build of both gave the same classes, except `collapse`, which came only
from a word in `docs/*.md`.

Two scan problems already existed. The config scans `docs/`, which the Docker build
leaves out, so the committed CSS and the image's CSS can differ. Python files are
not scanned, so badge classes set only in Python are missing from the CSS:
`bg-red-900`, `bg-slate-500`, `bg-amber-500/30`, `bg-sky-500/30`,
`text-black` and `bg-black`.

## Options Considered

- **A: Theme, dark variant and sources in `tailwind.css` (chosen).**
- B: Keep `tailwind.config.cjs` and load it with `@config`. Rejected because it is a
  compatibility route that would probably need a second migration.

## Decision

- The palettes, fonts, `xl` radius and `card` shadow move to `@theme`, and
  `tailwind.config.cjs` is deleted. Spacing `18` is built into v4.
- Automatic file detection is off (`source(none)`); every scanned path is listed.
- `docs/` is no longer scanned. `scaffold/apps/**/*.py` is.

## Consequences

### Positive
- ✅ One file holds the whole Tailwind setup.
- ✅ Local and Docker builds scan the same files.
- ✅ The missing badge classes appear.

### Negative
- ⚠️ Classes in a new location need a new `@source` line.

## Related Decisions

- [[20261208-0855-tailwind-4-accept-default-look]]
