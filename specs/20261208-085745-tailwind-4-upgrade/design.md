---
feature: 20261208-085745-tailwind-4-upgrade
branch: 20261208-063256-threat-risk-impact-areas
status: planned
created: 2026-12-08
decisions:
  - 20261208-0855-tailwind-4-accept-default-look
  - 20261208-0856-tailwind-4-config-in-css
---

# Tailwind 4 Upgrade

## Overview

Tailwind CSS goes from 3.4.10 to 4.3.5. The app keeps using the standalone binary,
so Node.js is still not needed. The config moves into `tailwind.css`, and the app
takes the v4 default look.

This work shares a branch with the impact areas feature
(`specs/20261208-063256-threat-risk-impact-areas/`) and its version, 2026.12.2.
The constitution allows one version bump per branch.

## User Stories

- As a developer, I want the current Tailwind version with its standard setup, so
  that the official docs apply to this app.
- As a user, I want every page and export to stay readable and usable after the
  upgrade.

### Acceptance Scenarios

1. **Given** a clean checkout, **when** the CSS is built locally or in Docker, **then**
   Tailwind 4.3.5 is used and both builds contain the same classes.
2. **Given** the light or dark theme, **when** a main page is opened, **then** its
   layout is intact and its text readable. Small differences in shadow, blur and
   outline are accepted.
3. **Given** a BIA, CSA or DPIA badge whose colour is set in Python, **then** it has
   that colour.
4. **Given** an HTML or PDF export, **then** it is fully styled.
5. **Given** an `app.css` that is not a v4 build or lacks the Python badge classes,
   **when** pytest runs, **then** a test fails.

## Components

### Build

- **`scaffold/tailwind_cli.py`:** `DEFAULT_VERSION` becomes `4.3.5`. The release asset
  names for the supported platforms are unchanged.
- **`scaffold/static/css/tailwind.css`:**
  - `@import "tailwindcss" source(none)` replaces the three `@tailwind` lines.
  - `@source` lists `scaffold/templates/**/*.html`, `scaffold/apps/**/*.html`,
    `scaffold/apps/**/*.py` and `scaffold/static/js/**/*.js`, as paths relative to
    the CSS file.
  - `@custom-variant dark` follows `data-theme="dark"`.
  - `@theme` holds the `primary`, `accent` and `surface` palettes, both fonts, the
    `xl` radius and the `card` shadow, with unchanged values.
  - The existing `@layer base` rules stay. `theme('fontFamily.sans')` becomes
    `var(--font-sans)`.
- **`tailwind.config.cjs`:** deleted.
- **`scaffold/static/css/app.css`:** rebuilt with `--minify` and committed.
- **`docker/Dockerfile`:** no change; it already passes the input and output paths.

The version and `tailwind.css` must change in the same commit. With the old input
file, v4 reports success but writes 23 KB of CSS instead of about 100 KB.

### Template fixes

- Replace the removed `*-opacity-*` classes with the `/<number>` form:
  `bia/components.html` (2), `bia/edit_component.html` (2) and
  `maturity/history.html` (1). In `csa/dashboard.html`, `border-opacity-10` is only
  removed: it has no effect today, and `/10` would make the line almost invisible.
- Rename `--radius-lg` in `tools/cloud_sovereignty.html` and `--radius-sm` in
  `tools/ai_act_checker.html`, including their uses. Tailwind 4 uses the same names.
- Fix pages that visibly break because a `<style>` block or Font Awesome now
  overrides a Tailwind class. In v4, Tailwind's classes sit in a cascade layer, and
  normal rules outside a layer win from them.

### Test

One pytest reads the committed `app.css`. It checks for the v4 banner and for
`bg-red-900`, `bg-slate-500`, `bg-amber-500/30`, `bg-sky-500/30`, `text-black` and
`bg-black`.

### Documentation

- **`docs/ui_styleguide.md`:** config location, how to add a source path, the full
  build command, and the minimum browsers. It now says `poetry run tailwind` works
  without arguments, but the helper does not add any paths.
- **`docs/extension_guide.md` and `docs/setup.md`:** the full build command.
- **`docs/history.md` and release notes:** the upgrade under 2026.12.2, the visual
  changes and the minimum browsers.

## Data Model

No changes. There is no migration.

## API/Interface

No changes to routes or the API. Visible changes:

- `shadow-sm` is heavier and `backdrop-blur-sm` is stronger.
- Backgrounds such as `hover:bg-[var(--color-surface)]/50` (26 uses) start working.
  v3 generated no CSS for them.
- `outline-none` no longer keeps a focus outline in high-contrast mode.
- Minimum browsers are Chrome 111, Safari 16.4 and Firefox 128. This also applies to
  people who open an HTML export.

## Constitution Check

- **Module ownership:** shared CSS and build; template fixes stay in their module.
- **Security and audit:** no change to roles, data or audit events.
- **Localization:** no new text.
- **Operations:** the Docker build downloads a larger binary (about 109 MB on Linux
  x64) and removes it afterwards, as it does now.

## Validation

- The full pytest suite, compared with a run before the upgrade.
- A local Docker build before merging. The `docker-publish` workflow is not a test,
  because it always pushes the image.
- Screenshots before and after of the main pages in light and dark and of the error
  pages, plus one export or print page per module that has one and one PDF export.
  They are not committed.

## Out of Scope

- Renaming classes to keep the v3 look, including `outline-none`.
- Redesigning pages or cleaning up old `<style>` blocks.
- Checksum verification of the downloaded binary.
- `scaffold/tools/security-roadmap.html`, which loads Tailwind from a CDN.

## Open Questions

- Which pages are affected by the cascade layer change. The screenshots will show
  this during implementation.
