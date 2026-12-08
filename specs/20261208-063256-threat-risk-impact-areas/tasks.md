---
feature: 20261208-063256-threat-risk-impact-areas
status: planned
created: 2026-12-08
chunk_size: adaptive
total_tasks: 6
estimated_lines: 670
---

# Impact Areas From the Threat Model: Tasks

## Overview

Threat scenarios and PASTA risk conclusions get the risk module's five impact
areas. The sync and the publish action copy them to the risk, where they are
read-only. See `design.md` and decisions `20261208-0633` … `-0641`. "Scenario N"
below means an acceptance scenario in `design.md`.

Estimates include tests. Each task contains the tests for its own code.

## Task List

### Foundation

#### Task 1: Columns, migration and audit
- **Estimate:** ~110 lines
- **Files:** `scaffold/apps/threat/models.py`,
  `migrations/versions/20261208_0001_threat_impact_areas.py` (new),
  `scaffold/core/audit.py`, `tests/test_threat_impact_areas_migration.py` (new)
- **Description:**
  - Add an `impact_areas` JSON column to `ThreatScenario` and
    `PastaRiskConclusion`. A missing value counts as an empty list.
  - Migration with down revision `20261129_0001`: add both columns, then copy
    `risk_impact_areas` rows through `threat_scenarios.risk_id` and
    `pasta_risk_conclusions.published_risk_id`, as a sorted list. Do not change
    the risk's rows. The downgrade drops both columns.
  - Add `impact_areas` to the audited `ThreatScenario` fields.
- **Depends on:** None
- **Acceptance:** Areas are copied for both kinds of link. Sources without a risk,
  or whose risk has no areas, count as empty. Manual risks are untouched. After
  a downgrade the risks still have their areas.
- **Evidence:** The migration test passes for upgrade and downgrade on SQLite.

### Core Implementation

#### Task 2: Scenario field and sync
- **Estimate:** ~150 lines
- **Files:** `scaffold/apps/threat/forms.py`, `scaffold/apps/threat/routes.py`,
  `scaffold/apps/threat/services.py`,
  `scaffold/apps/threat/templates/threat/scenario_form.html`,
  `scaffold/apps/threat/templates/threat/scenario_detail.html`,
  `scaffold/translations/en.json`, `scaffold/translations/nl.json`,
  `tests/test_threat_risk_sync.py`, `tests/test_threat_routes.py`,
  `tests/test_control_function_residual.py`
- **Description:**
  - Add the multi-select next to C/I/A, with choices from `impact_area_choices()`.
    Require at least one area when the treatment is Mitigate.
  - Save it in `scenario_new` and the edit route, pre-fill the edit form, and show
    the areas on the detail page.
  - `sync_scenario_to_risk` calls `set_impact_areas` on create and update. An empty
    list clears the risk's areas.
  - Add the areas to `_risk_sync_snapshot`, so the audit events include them.
  - Add impact areas to existing tests that submit a Mitigate scenario, such as
    `_scenario_form` in `test_control_function_residual.py`.
- **Depends on:** Task 1
- **Acceptance:** Scenarios 1, 2 and 3. Opening a linked risk keeps areas that the
  scenario also has (scenario 9). A changed area is in the
  `risk_synced_from_threat` event.
- **Evidence:** The new and existing scenario and sync tests pass.

#### Task 3: PASTA field and publishing
- **Estimate:** ~130 lines
- **Files:** `scaffold/apps/threat/models.py`, `scaffold/apps/threat/forms.py`,
  `scaffold/apps/threat/routes.py`, `scaffold/apps/threat/services.py`,
  `scaffold/apps/threat/templates/threat/pasta_risk_conclusion_form.html`,
  `scaffold/translations/en.json`, `scaffold/translations/nl.json`,
  `tests/test_threat_pasta_*.py`, `tests/test_threat_risk_sync.py`,
  `tests/test_risk_approval.py`
- **Description:**
  - Add the same field to the conclusion form, always required. Save and pre-fill it.
    Add the areas to the `pasta_risk_conclusion_scored` audit event.
  - Missing areas make `is_publishable` false and add an entry to `blocked_reasons`.
  - `publish_pasta_conclusion_to_risk` calls `set_impact_areas` on every publish, and
    the publish audit event includes the areas.
  - Add impact areas to the data of existing tests that publish a conclusion,
    including the stand-in conclusions (`SimpleNamespace`) in
    `test_threat_risk_sync.py` and `test_risk_approval.py`.
- **Depends on:** Task 1
- **Acceptance:** Scenarios 6 and 7. Both PASTA audit events include the areas.
- **Evidence:** All PASTA tests, `test_threat_risk_sync.py` and
  `test_risk_approval.py` pass.

#### Task 4: Read-only on the risk edit page
- **Estimate:** ~140 lines
- **Files:** `scaffold/apps/risk/services.py`, `scaffold/apps/risk/forms.py`,
  `scaffold/apps/risk/routes.py`, `scaffold/apps/risk/templates/risk/form.html`,
  `scaffold/translations/en.json`, `scaffold/translations/nl.json`,
  `tests/test_threat_risk_sync.py`, `tests/test_risk_routes.py`
- **Description:**
  - Add one helper that tells whether a risk comes from a scenario or a PASTA
    conclusion. Do not change `is_threat_linked`; it also controls the residual.
  - Add `RiskForm.lock_impact_areas`, which disables the field and stops requiring it,
    for both kinds of risk. On PASTA risks, lock only this field.
  - Do not write areas for these risks. Fill the disabled field from the risk on GET
    and on a failed POST.
  - Show a note, also without areas, that links to `threat.scenario_detail` or, for
    PASTA, `threat.model_detail`. Do not link to the conclusion form; only admins and
    assessment managers can open it.
  - `test_linked_risk_read_only_list_survives_failed_post` forces a failed save with an
    invalid impact area. Use another invalid field, such as the ticket URL.
- **Depends on:** Tasks 2 and 3
- **Acceptance:** Scenarios 4, 5 and 10. Posted areas are ignored. A risk without
  areas can be saved. A failed save still shows the areas. A
  user without a role can open the linked page.
- **Evidence:** The risk route and sync tests pass.

#### Task 5: Admin submissions and API
- **Estimate:** ~90 lines
- **Files:** `scaffold/apps/admin/routes.py`, `scaffold/apps/risk/services.py`, `tests/test_risk_api.py`,
  `tests/test_risk_routes.py`
- **Description:**
  - Admin risk edit: use the helper from Task 4, so a submission does not write or
    require the areas. The other fields work as before. Do not change the template
    (see Notes).
  - `apply_payload_to_risk`: ignore `impact_areas` for these risks and do not require
    it. Creating a risk works as before.
- **Depends on:** Task 4
- **Acceptance:** Scenario 8 for the admin form and the API, for both kinds of risk.
  Manual risks still require and save areas.
- **Evidence:** The API and admin risk tests pass.

### Integration & Polish

#### Task 6: Docs and release
- **Estimate:** ~50 lines
- **Files:** `docs/risk.md`, `docs/models.md`, `docs/history.md`, `pyproject.toml`,
  `specs/20261208-063256-threat-risk-impact-areas/release-notes.md` (new)
- **Description:**
  - Document where impact areas are set and by whom (admins and assessment managers;
    before, any logged-in user), the lock, the new requirement, the PASTA
    publish rule, the API behaviour and the migration.
  - Set the version to 2026.12.2 and name it in the history and release notes.
  - Run `graphify update .` if graphify is available.
- **Depends on:** Tasks 1–5
- **Acceptance:** The docs match the behaviour. The history entry and release notes
  name the version and the behaviour changes.
- **Evidence:** The full pytest suite passes. The migration runs up and down on a
  test database.

## Notes

- Tasks 2 and 3 do not depend on each other but edit the same files, so do them one
  after the other.
- Do not release before Task 5 is done. From Task 2 on, the sync overwrites areas
  that can still be edited on the risk page.
- Follow-up, not in this feature: `/admin/risks/create` and `/admin/risks/<id>` give a
  server error when opened, because `_risk_form.html` uses fields that `RiskForm` no
  longer has (such as `category`). Existing tests only submit these forms.
- Out of scope: deriving areas from C/I/A, changing the five areas, locking other
  fields on PASTA risks, and areas in the threat library or threat exports.

## Progress

- [x] Task 1: Columns, migration and audit
- [x] Task 2: Scenario field and sync
- [x] Task 3: PASTA field and publishing
- [x] Task 4: Read-only on the risk edit page
- [ ] Task 5: Admin submissions and API
- [ ] Task 6: Docs and release
