---
feature: 20261208-085745-tailwind-4-upgrade
status: planned
created: 2026-12-08
chunk_size: adaptive
total_tasks: 4
estimated_lines: 260
---

# Tailwind 4 Upgrade: Tasks

## Overview

Tailwind goes from 3.4.10 to 4.3.5, with its config in `tailwind.css` and the v4
default look. See `design.md` and decisions `20261208-0855` and `20261208-0856`.
"Scenario N" below means an acceptance scenario in `design.md`.

Estimates leave out the generated `app.css`. Work happens on branch
`20261208-063256-threat-risk-impact-areas`.

## Task List

### Foundation

#### Task 1: Baseline screenshots and template preparation
- **Estimate:** ~25 lines
- **Files:** `scaffold/apps/bia/templates/bia/components.html`,
  `scaffold/apps/bia/templates/bia/edit_component.html`,
  `scaffold/apps/csa/templates/csa/dashboard.html`,
  `scaffold/apps/maturity/templates/maturity/history.html`,
  `scaffold/apps/tools/templates/tools/cloud_sovereignty.html`,
  `scaffold/apps/tools/templates/tools/ai_act_checker.html`,
  `scaffold/static/css/app.css` (rebuilt with v3)
- **Description:**
  - Create a temporary Python environment outside the repo with `uv`, with the app and
    dev dependencies and Playwright's Chromium. Run the full pytest suite and note the
    result as the baseline.
  - Before any edit, run the app with test data and take screenshots in light and
    dark: login, home, the dashboard of each module, the risk and threat scenario
    forms, the BIA component pages, maturity history, an admin list, both tools pages
    and the three error pages (403, 429 and 500).
  - Also save one export or print page each for BIA, CSA, incident, maturity, threat
    and SSP, plus one PDF export. Keep the script and all output outside the repo.
  - `focus:ring-primary-200 focus:ring-opacity-50` → `focus:ring-primary-200/50`
    (4 places), and `ring-black ring-opacity-5` → `ring-black/5`.
  - Remove `border-opacity-10` from the CSA dashboard. It has no effect today, and
    `/10` would make the line almost invisible in v4.
  - Rename `--radius-lg` (cloud sovereignty) and `--radius-sm` (AI Act checker) to
    names Tailwind does not use, including their uses.
  - Rebuild `app.css` with 3.4.10. These edits also work in v3.
- **Depends on:** None
- **Acceptance:** No `*-opacity-*` colour classes are left in the templates, and the
  changed pages look the same as in the baseline.
- **Evidence:** The baseline test result and screenshots exist. A search for the old names finds nothing. The
  full pytest suite has no failures that were not in the baseline (61 failed, 906
  passed).

### Core Implementation

#### Task 2: Switch to Tailwind 4.3.5
- **Estimate:** ~125 lines, of which about 70 deleted
- **Files:** `scaffold/tailwind_cli.py`, `scaffold/static/css/tailwind.css`,
  `tailwind.config.cjs` (deleted), `scaffold/static/css/app.css` (rebuilt),
  `tests/test_tailwind_build.py` (new)
- **Description:**
  - Set `DEFAULT_VERSION` to `4.3.5`.
  - Move the theme, dark variant and source paths into `tailwind.css` as described in
    `design.md`, and delete the old config.
  - Rebuild `app.css` with `--minify`.
  - Add one test that checks `app.css` for the banner of `DEFAULT_VERSION` and for the
    six badge classes that are set only in Python.
  - Do all of this in one commit. The new binary with the old input file reports
    success but writes almost no CSS.
- **Depends on:** Task 1
- **Acceptance:** Scenarios 1, 3 and 5.
- **Evidence:** The new test fails on the v3 `app.css` and passes on the new one. The
  custom colours, fonts, radius and shadow have the same values as before. The only
  classes that disappear are ones no template uses. The Dockerfile's build command,
  run on a copy without the `.dockerignore` files, gives the same classes.

#### Task 3: Compare pages and fix what breaks
- **Estimate:** ~50 lines (uncertain; depends on what the comparison shows)
- **Files:** the affected templates, `scaffold/static/css/app.css` (if classes change)
- **Description:**
  - Take the same screenshots, exports and PDF and compare them with the baseline.
  - Look first at `<style>` blocks and Font Awesome icons that now override Tailwind
    classes, borders without a colour, link underlines on hover, and the backgrounds
    that start working.
  - Fix broken layout, unreadable text and missing controls. Leave differences in
    shadow, blur and outline.
  - If the fixes go past about 100 lines, stop and split the task.
- **Depends on:** Task 2
- **Acceptance:** Scenarios 2 and 4.
- **Evidence:** A list of the compared pages and exports with the result for each. The
  full pytest suite has no failures that were not in the baseline.

### Integration & Polish

#### Task 4: Docs and release notes
- **Estimate:** ~60 lines
- **Files:** `docs/ui_styleguide.md`, `docs/extension_guide.md`, `docs/setup.md`,
  `docs/history.md`,
  `specs/20261208-085745-tailwind-4-upgrade/release-notes.md` (new)
- **Description:**
  - Document the config location, how to add a source path, the minimum browsers and
    the full build command. The style guide and extension guide now show
    `poetry run tailwind` without the paths it needs.
  - Add the upgrade to the history and release notes under 2026.12.2, with the visual
    changes. Do not raise the version again.
  - Run `graphify update .` if graphify is available.
- **Depends on:** Task 3
- **Acceptance:** The documented command builds `app.css`, and the history and release
  notes name the version, visual changes and minimum browsers.
- **Evidence:** The documented command has been run. A search for `tailwind.config` in
  `docs/` finds nothing outside the history.

## Notes

- The tasks run in order. None can run in parallel, because Tasks 1 to 3 all rebuild
  `app.css`.
- Docker is not installed on the development machine used for planning. Task 2 checks
  the build command without it. Before merging, run
  `docker build -f docker/Dockerfile .` on a machine that has Docker.
- Do not use the `docker-publish` workflow as a test. It always pushes: on this branch
  it would publish an image tagged `2026.12.2`, and a merge to `main` also updates
  `latest`.
- Task 3 compared 131 URLs in light and dark, at 1280 and 390 px wide, in Chromium.
  Not tested: Firefox, Safari, hover colours, and the PDFs after completing the AI Act
  or cloud sovereignty questionnaire.
- In v4, `hidden` no longer wins over `inline-flex`, `inline-block` or `table` on the
  same element. Task 4 adds this to the style guide.
- Follow-ups, not in this feature. These bugs are the same on v3:
  - The maturity PDF has no styling, and the incident PDF has black text on dark blue.
    Scenario 4 is therefore not fully met for these two.
  - The Export button on the SSP page is nearly invisible in the light theme.
  - The Edit buttons on `/admin/authentication-methods` and
    `/admin/bia/information-labels` do not open their dialog.
  - `/threat/<id>/scenarios/new-from-library/<id>` gives a server error, because the
    code uses a `mitigation` field that `ThreatScenarioForm` does not have.
- Out of scope: see `design.md`.

## Progress

- [x] Task 1: Baseline screenshots and template preparation
- [x] Task 2: Switch to Tailwind 4.3.5
- [x] Task 3: Compare pages and fix what breaks
- [ ] Task 4: Docs and release notes
