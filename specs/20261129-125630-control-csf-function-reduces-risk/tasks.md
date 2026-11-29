---
feature: 20261129-125630-control-csf-function-reduces-risk
status: in-progress
created: 2026-11-29
chunk_size: adaptive
total_tasks: 9
estimated_lines: 910
---

# Control CSF Function Reduces Threat and Risk Residuals: Tasks

## Overview

Each CSA control gets a NIST CSF 2.0 function. When controls are linked to a
threat scenario or a standalone risk, they lower its residual values: Govern,
Identify, Protect and Detect lower the likelihood, and Respond and Recover
lower the impact. The amount is 0, 1 or 2 from the control's latest reviewed
D/E/OE assessment (cascade rule). The strongest control per axis counts, and
the floor is 1. The residual is recalculated on save, on a CSA review and on a
function change. See `design.md` and decisions `20261129-1300` … `-1312`.

Estimate: about 910 lines of code and tests, plus about 350 lines of dataset
changes (task 4). Tests go into `tests/test_control_function_residual.py`
unless stated otherwise.

## Task List

### Foundation

#### Task 1: Model, migration and audit field
- **Estimate:** ~90 lines
- **Files:** `scaffold/apps/csa/models/control.py`, `scaffold/apps/csa/models/__init__.py`,
  `migrations/versions/20261129_0001_csa_control_function.py`, `scaffold/core/audit.py`,
  `tests/test_control_function_residual.py`
- **Description:**
  - Add `CsfFunction` (govern, identify, protect, detect, respond, recover) and
    `LIKELIHOOD_FUNCTIONS` / `IMPACT_FUNCTIONS`.
  - Add `Control.function`, nullable, using the CSA `EnumValueType` convention
    with type name `csa_control_function`.
  - Migration: on Postgres, `CREATE TYPE` and add the column. On SQLite,
    `batch_alter_table`. The downgrade drops the column and the type. The
    down revision is `20261128_0001`.
  - Add `function` to the audited `Control` fields.
- **Depends on:** None
- **Acceptance:** The column exists after `flask db upgrade`. A control
  round-trips `function` on SQLite, and NULL is allowed. Changing the function
  writes an audit entry. The downgrade works.
- **Evidence:** The new model and audit tests pass. Upgrade and downgrade run
  cleanly against SQLite (the test DB).

### Core Implementation

#### Task 2: Reduction service [P]
- **Estimate:** ~120 lines
- **Parallel:** Can run with Task 3
- **Files:** `scaffold/apps/csa/services/control_effect.py` (new), tests
- **Description:**
  - `deoe_level(control) -> int`: the newest `Assessment` with `mode = deoe`
    and `status = reviewed` (by `reviewed_at`) across the control's templates.
    The cascade over the D, E and OE `is_met` values gives 2, 1 or 0. No such
    assessment gives 0.
  - `ControlEffect` dataclass: `likelihood_reduction`, `impact_reduction`,
    `likelihood_source`, `impact_source`, `likelihood_level`, `impact_level`,
    `applies`.
  - `control_effect(controls)`: the max per axis, routed by function. `applies`
    is true when any control has a function.
  - `apply_reduction(inherent, reduction) = max(1, inherent - reduction)`.
  - Pure CSA code, with no imports from threat or risk.
- **Depends on:** Task 1
- **Acceptance:** Every row of the cascade table in decision 1305 is covered.
  Submitted-but-unreviewed and standard-mode assessments give 0. The newest
  reviewed assessment wins. Two Protect controls (1 and 2) give 2. A control
  without a function is ignored and `applies` is false. The floor holds on
  both axes.
- **Evidence:** The unit tests for the service pass.

#### Task 3: Importer reads `function` [P]
- **Estimate:** ~70 lines
- **Parallel:** Can run with Task 2
- **Files:** `scaffold/apps/csa/services/control_importer.py`, `tests/test_control_importer.py`
- **Description:**
  - `ControlMetadata.function: CsfFunction | None`.
  - `_normalise_control_metadata` reads `entry["function"]` without regard to
    case. An unknown value raises `ValueError`, which becomes an import error
    for that entry.
  - `_create_control_with_template` sets the function. `upsert_control`
    overwrites it only when it is provided.
  - `_parse_nist_lines` handles a `function <Name>` line.
  - `build_control_metadata(..., function=None)` is used by the admin manual
    create.
  - `ImportStats` gains `changed_function_ids: set[int]`, which task 8 uses.
- **Depends on:** Task 1
- **Acceptance:** Importing JSON with `"function": "protect"` or `"Protect"`
  sets it. An unknown value gives an error entry and the other entries are
  still imported. A re-import without the key keeps the stored function. A
  NIST text entry with a `function` line is parsed.
- **Evidence:** The importer tests pass, and the existing importer tests still
  pass.

#### Task 4: Dataset functions
- **Estimate:** ~350 changed lines of data, no logic
- **Files:** `iso_27002_controls.json`, `nist_sp_800-53r5_controls.json`
- **Description:** Add a function to each of the 28 ISO controls (judged per
  control) and each of the 324 NIST controls:
  - Family defaults: PM/PL/PS/PT/SR and every `-1` Policy and Procedures
    control → Govern. RA/CA → Identify. AC/AT/CM/IA/MA/MP/PE/SA/SC/SI →
    Protect. AU → Detect. IR → Respond. CP → Recover.
  - Exceptions: CM-8 → Identify. SI-4 and CA-7 → Detect. CP-10 → Recover,
    plus any others found while doing this.
  - Note the exceptions in the commit message so the engineer can review them.
- **Depends on:** Task 3
- **Acceptance:** Both built-in imports run without errors, and every control
  gets a non-null function.
- **Evidence:** A test imports both built-in datasets and asserts there are no
  errors and `Control.query.filter(Control.function.is_(None)).count() == 0`.
  The engineer has reviewed the mapping diff.

#### Task 5: Admin function field and column
- **Estimate:** ~70 lines
- **Files:** `scaffold/apps/admin/forms.py`, `scaffold/apps/admin/routes.py`,
  `scaffold/apps/admin/templates/admin/controls.html`,
  `scaffold/apps/admin/templates/admin/control_edit.html`,
  `scaffold/translations/en.json`, `scaffold/translations/nl.json`, tests
- **Description:**
  - Add a `function` `SelectField` (blank "not classified" plus the 6
    functions) to `ControlCreateForm` / `ControlUpdateForm`. Save it in the
    create and `edit_control` routes.
  - The control list gets a function badge column (GV, ID, PR, DE, RS, RC,
    with full-name tooltips).
  - EN and NL keys `csa.controls.function.*` and `.badge.*` (NL: Besturen,
    Identificeren, Beschermen, Detecteren, Reageren, Herstellen).
- **Depends on:** Task 1
- **Acceptance:** An admin can set, change and clear the function. The list
  shows the badge, and a control without a function shows none.
- **Evidence:** The route tests (POST to create and edit, GET the list) pass,
  and the translation key-parity test passes.

#### Task 6: Threat scenario computed residual, end to end
- **Estimate:** ~220 lines
- **Files:** `scaffold/apps/threat/services.py`, `scaffold/apps/threat/routes.py`,
  `scaffold/apps/threat/forms.py`, threat scenario form and detail templates,
  `scaffold/templates/partials/control_effect.html` (new, shared, next to `asset_picker.html`),
  translations, tests
- **Description:**
  - `apply_control_residual(scenario) -> ControlEffect`: when `applies` is
    true, set `residual_likelihood` and `residual_impact` from the inherent
    values and the reduction, then call `apply_residual_risk_score`.
  - The create and edit routes call it after `_attach_controls()` and before
    `sync_scenario_to_risk()`. When `applies` is true, the posted residual
    values are ignored.
  - The shared macro `control_effect_panel(effect)` shows, per axis, the
    source control, its function badge, its D/E/OE level ("D+E+OE", "D+E",
    "Design only" or "no reviewed D/E/OE assessment") and the reduction (−0,
    −1 or −2).
  - The scenario form disables the residual selects when the residual is
    computed and shows the panel. The scenario detail page shows the panel.
  - The control picker shows a function badge for each option.
  - EN and NL labels.
- **Depends on:** Tasks 2, 5
- **Acceptance:** Design scenarios 1–4, 7, 8 and 9. Creating a scenario with
  likelihood 4 and a fully effective Protect control gives residual
  likelihood 2, and the linked risk's `residual_chance` becomes `unlikely`. A
  scenario without controls that have a function keeps the manual residual
  values it was posted with. Removing the last control that has a function
  switches the form back to manual, and the previously computed values stay
  filled in as the starting point.
- **Evidence:** The route tests for threat create and edit pass, including
  the case where the last control with a function is removed. A rendered
  form contains the panel and the disabled residual selects. The existing
  threat and threat-risk-sync tests pass.

#### Task 7: Standalone risk computed residual
- **Estimate:** ~140 lines
- **Files:** `scaffold/apps/risk/services.py`, `scaffold/apps/risk/routes.py`,
  `scaffold/apps/risk/forms.py`, `scaffold/apps/risk/templates/risk/form.html`,
  `scaffold/apps/admin/routes.py` (admin risk create/edit), tests
- **Description:**
  - `apply_control_residual(risk) -> ControlEffect`: map
    `CHANCE_WEIGHTS`/`IMPACT_WEIGHTS` to 1..5, reduce, map back to the enums,
    and set `residual_chance` and `residual_impact`.
  - Called in `create` and in `edit` for non-linked risks only, after
    `_apply_residual_fields`, so it overrides the posted values when `applies`
    is true. Threat-linked risks are untouched: they already get their values
    through the sync.
  - Reuse `control_effect_panel`. Disable the residual selects when the
    residual is computed, and add picker badges.
  - Other write paths for standalone risks:
    - **REST API:** call `apply_control_residual(risk)` at the end of
      `apply_payload_to_risk` (`risk/services.py:354`), after the payload's
      residual values are applied, so the computed residual wins when
      `applies` is true. Skip this for threat-linked risks.
    - **Admin risk create/edit:** call it after `risk.controls` is set in
      `admin/routes.py` (around lines 1304 and 1445). Skip this for
      threat-linked risks.
- **Depends on:** Tasks 2, 6
- **Acceptance:** A standalone risk with chance `likely` and a Protect control
  at D+E gets residual `possible`. A threat-linked risk is not recalculated
  from its own controls. `mitigated` keeps its meaning. An API PUT with
  `residual_chance` on a risk whose residual is computed keeps the computed
  value. Admin risk create and edit compute the residual as well.
- **Evidence:** The risk route, API and admin risk tests pass, and the
  existing risk, risk API and risk approval tests pass.

### Integration & Polish

#### Task 8: Recalculation trigger
- **Estimate:** ~120 lines
- **Files:** `scaffold/apps/risk/services.py`, `scaffold/apps/csa/routes.py`,
  `scaffold/apps/admin/routes.py`, tests
- **Description:**
  - `recalculate_residuals_for_controls(control_ids, *, trigger: dict)`
    (decision 1311). It finds the non-archived scenarios and the open,
    standalone risks that link any of the controls, using one bulk
    `risk_id IN` query to tell the standalone risks apart.
  - It runs the apply functions, calls `sync_scenario_to_risk` for the
    scenarios, and logs `residual_recalculated_from_controls` for each changed
    record with `trigger`. Threat is imported lazily.
  - Called from:
    - the CSA `approve` branch, D/E/OE only, before the commit (lazy import);
    - admin `edit_control` when the function changed;
    - the admin import routes for `ImportStats.changed_function_ids`: the
      built-in import (`admin/routes.py:219`) and the file import
      (`admin/routes.py:258`). No CLI path calls the importer.
- **Depends on:** Tasks 3, 6, 7
- **Acceptance:** Design scenarios 10 and 11. Approving a D/E/OE assessment
  lowers the residual of a linked scenario and its risk. A risk owner's
  approval resets when the residual changed. The audit event names the
  assessment id. Archived scenarios and closed risks are skipped. Approving a
  standard-mode assessment changes nothing.
- **Evidence:** The trigger tests pass (review, function edit, import), and the
  existing CSA review tests pass.

#### Task 9: Docs, version and release notes
- **Estimate:** ~60 lines
- **Files:** `pyproject.toml`, `docs/history.md`, `docs/models.md`, `README.md`,
  `specs/20261129-125630-control-csf-function-reduces-risk/release-notes.md`
- **Description:**
  - Bump the version to **2026.11.9**.
  - Add a history row that links to the release notes.
  - `docs/models.md`: `Control.function` and the residual rule.
  - README: the CSF function, the residual rule and the computed/manual modes.
  - Release notes: the migration, the "re-run the built-in ISO/NIST import to
    fill functions" step, and the possible risk-approval resets after a CSA
    review.
  - Run `graphify update .`
- **Depends on:** Tasks 1–8
- **Acceptance:** The version is bumped once and named in the history and the
  release notes.
- **Evidence:** The full `pytest` suite passes, and `graphify update .` runs
  cleanly.

## Notes

- Open questions from the design, resolved:
  - The recalculation lives in `risk/services.py` (lazy threat import, as
    `risk/routes.py:edit` does today). CSA calls it through a lazy import.
  - The standalone check is one query per form (already done in `edit`) and
    one bulk query in the recalculation.
  - Archived scenarios and closed risks are skipped by the recalculation.
- Branch dependency: this branch starts from
  `20261128-193500-csa-design-existence-operating-effectiveness`, which is not
  yet merged into `main`. Merge that branch first, or rebase this one after it
  is merged.
- Write paths checked during `/minispec.analyze`:
  - Standalone risks are written by the risk form, the admin risk form and the
    REST API. All three are covered by Task 7.
  - PASTA "generate scenario", the per-scenario "sync risk" button and the
    `sync` CLI command only read the stored scenario residual, so they need no
    change.
  - The threat exports show neither controls nor residual values, so they are
    not affected.
- Found during implementation (existing bugs, not fixed here):
  - The admin "new control" button links with a GET to `admin.create_control`,
    which only accepts POST.
  - `admin/_risk_form.html` renders `form.category`, which `RiskForm` doesn't
    have, so the admin risk edit page fails on GET. POST works.
  - The `admin.controls` identifier/keyword filters reference
    `Control.identifier` / `Control.title`, which don't exist.
  - Baseline before this feature: 198 failing tests, mostly environment-related
    (`/backups` not writable). No new failures in the CSA, control, risk,
    threat, admin and SSP suites.
- The residual panel reflects the controls as saved (or as posted on a
  re-rendered form). It doesn't update live while checkboxes are toggled.
- Re-importing overwrites functions that admins changed by hand (decision 1312).
- Deferred: several functions per control, summed reductions, a manual
  override of the computed residual, and a backfill in the migration.

## Progress
- [x] Task 1: Model, migration and audit field
- [x] Task 2: Reduction service
- [x] Task 3: Importer reads `function`
- [x] Task 4: Dataset functions
- [x] Task 5: Admin function field and column
- [x] Task 6: Threat scenario computed residual, end to end
- [x] Task 7: Standalone risk computed residual
- [x] Task 8: Recalculation trigger
- [ ] Task 9: Docs, version and release notes
