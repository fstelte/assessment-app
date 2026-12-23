---
type: decision
id: 20261223-0915-kola-brand-assets-placement
date: 2026-12-23
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/static/brand/
  - scaffold/static/fonts/
  - scaffold/templates/base.html
  - scaffold/templates/partials/navigation.html
  - scaffold/apps/auth/templates/auth/login.html
  - scaffold/templates/errors/429.html
  - scaffold/templates/errors/forbidden.html
  - scaffold/templates/errors/server_error.html
  - tests/test_kola_branding.py
  - docs/kola-styleguide.md
  - docs/ui_styleguide.md
tags: [branding, kola, assets, icons]
participants: [Ferry Stelte, Claude]
---

# Kola logo, fonts and icons: where they live and where they appear

## Context

The Kola brand kit arrived in an untracked `Styling/` folder: logo variants
(regular, dark, mono, mono-white, icon, favicons, 192/512 PNGs), self-hosted
Inter and Space Grotesk variable fonts with licences, `kola-theme.css` and a
Dutch `STYLEGUIDE.md`. The guide recommends Lucide icons; the app uses Font
Awesome in ~108 places.

## Options Considered

Logo use: **nav + login + favicons (chosen)** / nav + favicons / favicons + text brand.
Icons: **keep Font Awesome (chosen)** / switch to Lucide.
Folder: **move into app and docs, delete `Styling/` (chosen)** / commit `Styling/`
as source and copy.

## Decision

- **Logo**: the nav brand becomes the Kola logo (`kola-logo-donker` in dark,
  `kola-logo` in light, `alt="Kola"`, at least 80 px wide). Login/auth pages show
  a larger logo. Favicon (`.ico` + `.svg`), apple-touch-icon and a small web
  manifest with the 192/512 icons. Mono variants are shipped for later use.
- **Icons**: Font Awesome stays; icons take Kola colours through the remap.
- **Files**: logos → `scaffold/static/brand/`, fonts + licences →
  `scaffold/static/fonts/`, guide → `docs/kola-styleguide.md` (linked from
  `docs/ui_styleguide.md`, which also documents the palette remap).
  `kola-theme.css` is folded into `tailwind.css`. `Styling/` is removed.

## Consequences

### Positive
- ✅ One copy of every asset; fonts are self-hosted (no external requests, CSP unchanged).
- ✅ No icon churn.

### Negative
- ⚠️ Departs from the guide's Lucide advice.
- ⚠️ Two logo variants must be swapped by theme.

## Related Decisions

- [[20261223-0900-kola-remap-palettes-not-templates]]
- [[20261223-0905-kola-dark-default-light-optional]]
- [[20261223-0910-kola-rename-ui-only]]
