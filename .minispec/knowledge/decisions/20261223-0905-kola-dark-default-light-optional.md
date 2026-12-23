---
type: decision
id: 20261223-0905-kola-dark-default-light-optional
date: 2026-12-23
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/static/css/tailwind.css
  - scaffold/templates/base.html
tags: [ui, theme, branding, kola]
participants: [Ferry Stelte, Claude]
---

# Kola keeps dark as the default theme; light stays optional

## Context

The Kola guide puts light first (white surfaces on a light lila page) with
`data-theme="dark"` as an option. The app defaults to dark
(`theme_preference` default `"dark"`), and its templates use palette shades
picked for dark backgrounds (`text-slate-200`, `bg-slate-900`, ...). Light mode
today only flips the app's semantic CSS variables, not those palette classes.

## Options Considered

- **A: Dark default, Kola dark palette; light optional with Kola light tokens (chosen).**
- B: Light default as in the guide. Rejected: templates written for dark would
  look wrong unless every page is fixed or the neutral scale flips.
- C: Dark default plus a theme-aware neutral scale that inverts in light mode.
  Rejected for now: more CSS logic and a full visual pass in both themes.

## Decision

- Default stays `dark`; no change to `theme_preference` or the login page.
- The remapped palettes are tuned to Kola's **dark** tokens.
- Light mode maps the semantic variables (`--color-bg`, `--color-card`,
  `--color-text`, ...) to Kola's **light** tokens. Light mode works as well as
  it does now and does not get worse.

## Consequences

### Positive
- ✅ No data or default changes; lowest visual risk.
- ✅ Matches what existing users see now (dark).

### Negative
- ⚠️ First impression differs from the guide's light-first examples.
- ⚠️ Light mode stays partial; palette classes keep their dark-oriented shades.

## Related Decisions

- [[20261223-0900-kola-remap-palettes-not-templates]]
