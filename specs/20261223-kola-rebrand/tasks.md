---
feature: kola-rebrand
status: implemented
created: 2026-12-23
chunk_size: adaptive
total_tasks: 5
estimated_lines: 450
branch: 20261222-082115-description-create-api
---

# Kola rebrand tasks

## Overview

Applies the Kola brand kit from `Styling/` to the web UI: Kola colours through a
Tailwind palette remap (no template rewrite), self-hosted Inter and Space
Grotesk fonts, the logo in the nav and on login, favicons, touch icon and manifest,
and the name "Kola" in the UI translations. Dark stays the default. Built on the
existing branch, inside release 2026.12.4 (no extra version bump).

Design: [design.md](design.md). Decisions: `20261223-0900` … `20261223-0920` in
`.minispec/knowledge/decisions/`.

## Task List

### Foundation

#### Task 1: Move brand assets
- **Estimate:** ~20 lines (plus binary files)
- **Files:** `scaffold/static/brand/*` (all files from `Styling/kola-logo/`),
  `scaffold/static/fonts/Inter-Variable.woff2`,
  `scaffold/static/fonts/SpaceGrotesk-Variable.woff2`,
  `scaffold/static/fonts/Inter-LICENSE.txt`,
  `scaffold/static/fonts/SpaceGrotesk-LICENSE.txt`,
  `scaffold/static/brand/site.webmanifest` (new)
- **Description:** Copy every logo variant, favicon, touch icon and 192/512 PNG
  to `scaffold/static/brand/`, and the fonts and licences to `scaffold/static/fonts/`.
  Add `site.webmanifest` (name/short_name "Kola", 192/512 icons, `theme_color`
  brand orange `#e8762b`, `background_color` dark page `#1c0d0a`,
  `display: browser`). `Styling/` stays until Task 5.
- **Depends on:** None
- **Acceptance:** Files exist at the new paths; the manifest is valid JSON.
- **Evidence:** `python -m json.tool scaffold/static/brand/site.webmanifest`
  succeeds; directory listing matches the kit.

#### Task 2: Kola tokens, fonts and semantic variables
- **Estimate:** ~100 lines (incl. test)
- **Files:** `scaffold/static/css/tailwind.css`, `scaffold/static/css/app.css` (rebuilt),
  `tests/test_tailwind_build.py`
- **Description:**
  - `@font-face` for Inter and Space Grotesk (`url("../fonts/...")`,
    `font-display: swap`).
  - `--font-sans: "Inter", system-ui, sans-serif`; add `--font-display`; base
    rule gives `h1`–`h3` `font-family: var(--font-display)`.
  - Kola variable blocks: dark values on `:root` (default), light values on
    `html[data-theme='light']`.
  - Map the app's `--color-bg/surface/card/border/border-soft/text/muted/accent/
    danger/warning/success/info`, `--focus-ring` and `--shadow-soft` to Kola
    tokens (table in design.md).
  - Kola `:focus-visible` outline and the `prefers-reduced-motion` rule.
  - Rebuild `app.css` with `scaffold/tailwind_cli.py ... --minify` (the build
    tests expect minified output).
  - Extend `tests/test_tailwind_build.py`: the built `app.css` contains an
    `@font-face` for `Inter` and for `Space Grotesk` (with `../fonts/` URLs) and
    the Kola dark page colour `#1c0d0a` (constitution III).
- **Depends on:** Task 1
- **Acceptance:** Page background, cards, text and links use Kola colours in
  both themes; body text renders in Inter, headings in Space Grotesk.
- **Evidence:** `pytest tests/test_tailwind_build.py` passes; Tailwind build
  succeeds; fonts load with status 200 in the browser (network tab or screenshot).

### Core Implementation

#### Task 3: Palette remap and primary-button rule
- **Estimate:** ~145 lines (incl. test)
- **Files:** `scaffold/static/css/tailwind.css`, `scaffold/static/css/app.css` (rebuilt),
  `tests/test_tailwind_build.py`
- **Description:**
  - Redefine in `@theme` (50–950):
    - neutrals `slate`, `gray`, `zinc`, `neutral`, `stone`, `surface` → warm brown/lila scale
    - `primary`, `indigo`, `violet`, `purple`, `accent` → brand orange
    - `red`, `rose` → danger
    - `amber`, `yellow`, `orange` → warning
    - `green`, `emerald`, `teal`, `lime` → success
    - `blue`, `sky`, `cyan` → info

    Use the anchors in design.md and pick the shades in between.
  - Rule: `.text-white` on `bg-primary-500/600/700`, `bg-indigo-600`,
    `bg-blue-500/600/800` (including their `hover:` variants) →
    `color: var(--on-brand)`.
  - Grep templates, Python and JS for hard-coded hex or `[#...]` colours that
    bypass the remap; list them and fix only those that clash with the Kola look.
  - Rebuild `app.css`.
  - Extend `tests/test_tailwind_build.py` (constitution III): the built
    `app.css` defines `--color-primary-600` as the Kola brand orange (not the
    old indigo `#4f46e5`), and contains the `on-brand` rule that sets
    `color: var(--on-brand)` for `.text-white` on `.bg-primary-600`.
  - Visual check: a throwaway contrast script in the scratchpad (not committed)
    and screenshots of login, dashboard, a list page, a form and a page with
    flash alerts, in dark and light.
- **Depends on:** Task 2
- **Acceptance:**
  - No default slate, indigo or blue colours remain visible.
  - Primary buttons are orange with dark-brown text.
  - Status badges and alerts use Kola status colours.
  - Light mode is not worse than before.
- **Evidence:** contrast script output showing ≥4.5:1 for at least these pairs:
  - `slate-200`/`slate-900`
  - `slate-400`/`slate-800`
  - `slate-300`/`slate-950`
  - on-brand/`primary-600`
  - `red-200` on `red-500/10` over the page colour
  - `yellow-200` on `yellow-400/10` over the page colour
  - `green-200` and `blue-200` equivalents

  Also: `pytest tests/test_tailwind_build.py` passes, screenshots are shared in
  the task review, and the build succeeds.

#### Task 4: Logo, favicons and rename [P]
- **Estimate:** ~60 lines templates/JSON + ~45 lines tests
- **Parallel:** Can run alongside Tasks 2–3 (needs only Task 1)
- **Files:** `scaffold/templates/base.html`,
  `scaffold/templates/partials/navigation.html`,
  `scaffold/apps/auth/templates/auth/login.html`,
  `scaffold/templates/errors/429.html`, `scaffold/templates/errors/forbidden.html`,
  `scaffold/templates/errors/server_error.html`,
  `scaffold/translations/en.json`, `scaffold/translations/nl.json`,
  `tests/test_kola_branding.py` (new)
- **Description:**
  - `base.html` `<head>`: `favicon.ico`, `favicon.svg` (`type="image/svg+xml"`),
    `apple-touch-icon.png`, manifest link, `<meta name="theme-color">`. Skip in
    `export_mode` where not relevant.
  - Nav: replace the text brand with `<img>`. `kola-logo-donker.svg` when the
    theme is dark, `kola-logo.svg` when light. Set `alt` from
    `_('app.navigation.brand')`, give it an explicit width of at least 80 px,
    and keep the same link.
  - Login: a larger centred logo above the form, with the same theme switch.
  - Standalone error pages (`errors/429.html`, `errors/forbidden.html`,
    `errors/server_error.html`) do not extend `base.html`. Add the
    `favicon.ico`, `favicon.svg` and `apple-touch-icon` links to their `<head>`.
  - en/nl.json: "Assessment Platform" → "Kola" in `app.title` and
    `app.navigation.brand`. Also rename the changelog intro
    `pages.changelog.intro`: en "…delivered to the assessment platform" →
    "…delivered to Kola"; nl "…voor het assessmentplatform" → "…voor Kola".
  - Tests:
    - the login page renders "Kola" in `<title>`, the logo `<img>` with alt "Kola", and the favicon/manifest links
    - an authenticated page shows the dark logo by default and the light logo for a `theme_preference == 'light'` user
    - `/static/brand/favicon.svg`, `/static/brand/site.webmanifest` and `/static/fonts/Inter-Variable.woff2` return 200
    - the forbidden error page includes the favicon link
- **Depends on:** Task 1
- **Acceptance:** Browser tab, nav and login show Kola; no "Assessment Platform"
  is left in the UI translations; MFA issuer and API title are unchanged.
- **Evidence:** `pytest tests/test_kola_branding.py` passes; the related suites
  (`tests/test_auth*`, translation/key checks if any) still pass;
  `pytest tests/test_translation_keys.py` passes;
  `grep -i "assessment platform\|assessmentplatform" scaffold/translations/en.json scaffold/translations/nl.json`
  finds nothing.

### Integration & Polish

#### Task 5: Docs, release notes and clean-up
- **Estimate:** ~80 lines docs
- **Files:**
  - `docs/kola-styleguide.md` (new, moved from `Styling/kola-tailwind/STYLEGUIDE.md`)
  - `docs/ui_styleguide.md`
  - `specs/20261222-082115-description-create-api/release-notes.md` (2026.12.4)
  - `docs/history.md`
  - delete `Styling/`
  - `scaffold/static/css/app.css` (final build)
- **Description:**
  - Move the guide. Note at the top that the app applies it through a palette
    remap, and that the `kola-theme.css` token classes are not enabled.
  - `ui_styleguide.md`: replace the slate/indigo description with a Kola section:
    - fonts
    - the dark default
    - the remap table and the fact that class names no longer match the colour shown
    - the primary-button `on-brand` rule
    - prefer semantic variables in new templates
    - logo usage
    - Font Awesome kept
  - Add Kola to the 2026.12.4 release notes and its `history.md` row.
  - Delete `Styling/` (all contents now live in `scaffold/static/` or `docs/`;
    `kola-theme.css` is folded into `tailwind.css`).
  - Final `app.css` build; `graphify update .`.
- **Depends on:** Tasks 1–4
- **Acceptance:** Docs describe the Kola setup; `Styling/` is gone; nothing in
  the repo references `Styling/`.
- **Evidence:** `git status` shows `Styling/` removed (it was never tracked);
  `grep -r "Styling/" --include=*.md --include=*.html --include=*.css .` finds
  nothing outside the specs; the full `pytest` suite passes.

## Notes

- **Dependencies:** 1 → 2 → 3; 1 → 4 (parallel with 2–3); 5 last.
- **No version bump:** this branch already raised the version to 2026.12.4.
- **Exports:** BIA exports inline `app.css`, so the fonts fall back to `system-ui`
  there. This is accepted and needs no work.
- **CSP:** all assets are same-origin. Confirm no CSP violations in the browser
  console during Task 4.
- **Light mode** stays partial by design (decision 20261223-0905).
- **Deferred:**
  - Kola token classes and template migration
  - light as the default
  - Lucide icons
  - renaming the MFA issuer, API title and README
  - applying the guide's copy rules

## Outcome

- **Dashboard headers (added after Task 5, commit 7ffb6c7):** the BIA, BIA
  context, CSA, DPIA, Incident, Maturity and Threat headers share the Kola
  `--hero-*` variables. The Risk dashboard header and the dark cards below
  the headers still use hard-coded colours.
- **Full test suite not completed.** The run was stopped after about 70 minutes
  at the engineer's request; a full run takes an estimated 4.5 hours. Targeted
  suites pass: `test_tailwind_build`, `test_kola_branding`,
  `test_translation_keys`.
- **Failures that predate this feature** (they fail the same way on
  commit 35f37eb, before the Kola changes):
  - `test_bia_forms.py`: 3 tests
  - `test_bia_routes.py`: 5 tests
  - `test_threat_routes.py`: 19 tests (`DetachedInstanceError` on `admin_user`)
  - `test_auth_login_audit.py`: 1 test; `test_auth_mfa.py`: 2 tests;
    `test_no_eager_translations.py`: 1 test

  Likely common cause: tests write to the real `C:\backups\logs\audit.log`
  and fail to rotate it, which also makes the suite very slow.

## Progress
- [x] Task 1: Move brand assets
- [x] Task 2: Kola tokens, fonts and semantic variables
- [x] Task 3: Palette remap and primary-button rule
- [x] Task 4: Logo, favicons and rename
- [x] Task 5: Docs, release notes and clean-up
