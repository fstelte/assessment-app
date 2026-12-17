---
feature: 20261217-082705-description-configurable-default
status: planned
created: 2026-12-17
chunk_size: adaptive
total_tasks: 5
estimated_lines: 890
---

# Configurable Values for MTD, RTO, RPO and MASL: Tasks

## Overview

MTD, RTO, RPO and MASL become dropdowns, filled from two lists that admins
manage. See `design.md` and decisions `20261217-0829`, `-0835`, `-0840`,
`-0850` and `-0930`.

Estimates include tests. Each task contains the tests for its own code.

## Task List

### Foundation

#### Task 1: Read working days and compare values
- **Estimate:** ~130 lines
- **Files:** `scaffold/apps/bia/models/__init__.py`, `scaffold/apps/bia/routes.py`,
  `tests/test_bia_component_tier.py`
- **Description:**
  - `parse_duration_seconds` reads `working day(s)`, `business day(s)`,
    `werkdag` and `werkdagen` as 86400 seconds each. Other input gives the same
    result as before.
  - Add `recovery_option_key(kind, text)`. It returns a comparison key, or
    `None` when the whole text is not a number with a unit (durations) or a
    number from 0 to 100 with an optional `%` (MASL). The duration key holds the
    seconds and whether the unit is working days.
  - A value in working days never equals a tier goal, in `_apply_availability` and
    in `recovery_source`.
  - The summary export shows MASL values with the same key once.
- **Depends on:** None
- **Acceptance:** "5 working days" is 432000 seconds and "1 week" is still
  604800. "4 h", "240 min" and "4 Hours" have the same key. "5 days" and "5
  working days" have different keys. "99.5%" and "99,5" have the same key. "-",
  "none", "immediate", "4 hours during office hours" and "101%" have no key.
  "5 working days" with a 5-day tier goal stays stored and is `manual`. The
  summary shows "99.9%" and "99,9%" as one value.
- **Evidence:** The new parser and key tests pass, and the existing parser tests
  pass unchanged.

#### Task 2: Table and default values
- **Estimate:** ~130 lines
- **Files:** `scaffold/apps/bia/models/__init__.py`,
  `migrations/versions/20261217_0001_bia_recovery_options.py` (new),
  `tests/test_bia_recovery_options_migration.py` (new)
- **Description:**
  - Add the `RecoveryOption` model (`bia_recovery_options`: `id`, `kind`,
    `label`, unique on `kind` + `label`).
  - Add a function that returns the options of one kind in order: durations from
    short to long with calendar time before working days at equal length, and
    service levels from high to low.
  - Migration with down revision `20261208_0001`: create the table and insert the
    17 defaults. The downgrade drops the table. Do not import application code.
- **Depends on:** Task 1
- **Acceptance:** After the upgrade there are 10 durations and 7 service levels,
  in the order of the design. Every default has a key, with no duplicates.
  Stored availability values are unchanged.
- **Evidence:** The migration test passes for upgrade and downgrade on SQLite.

### Core Implementation

#### Task 3: Dropdowns on the availability forms [P]
- **Estimate:** ~300 lines
- **Parallel:** Can run with Task 4. Both change the translation files.
- **Files:** `scaffold/apps/bia/forms.py`, `scaffold/apps/bia/routes.py`,
  `scaffold/apps/bia/templates/bia/manage_item_availability.html`,
  `scaffold/apps/bia/templates/bia/manage_component_availability.html`,
  `scaffold/translations/en.json`, `scaffold/translations/nl.json`,
  `tests/test_bia_component_tier.py`, `tests/test_bia_routes.py`
- **Description:**
  - Change the four fields to dropdowns. One helper sets the choices and the
    selected value for a component; both pages and `update_availability` use it.
  - The empty choice is "Follow tier (4 h)" for RTO/RPO with a tier goal,
    otherwise "Not set".
  - Preselect the equivalent list value. When there is none, show "Current
    value: ..." and "Choose a value", which is rejected on save.
  - Reject values that are not in the list, with a message that the value is no
    longer available, and fields that are missing from the
    request, so that a partial request cannot clear a value.
  - Keep the rule that a value equal to the tier goal is stored as empty, and
    keep the tier hint and "manual" marker.
  - Link the old value and the error to the dropdown with `aria-describedby`, and
    set `aria-invalid` on a field with an error.
  - Remove the free-text placeholders that are no longer used.
  - Update the existing tests that post or expect free text. The test database
    has no migration data, so add the options in a fixture.
  - Add a test that every new text exists in both languages. The current
    translation tests do not cover the BIA texts.
- **Depends on:** Task 2
- **Acceptance:** On both pages, "4 h" opens as "4 Hours", and an unmatched old
  value is shown, blocks saving and stays stored. Choosing a list value saves
  its label. "Follow tier" stores empty. A forged or missing value is rejected,
  also by `update_availability`. After a failed save, the user's other choices
  are kept, also when an admin deleted a value while the form was open. With an
  empty list, only "Follow tier" or "Not set" is offered.
- **Evidence:** `test_bia_component_tier.py`, `test_bia_routes.py` and the new
  translation test pass.

#### Task 4: Admin page for the lists [P]
- **Estimate:** ~275 lines
- **Parallel:** Can run with Task 3. Both change the translation files.
- **Files:** `scaffold/apps/admin/forms.py`, `scaffold/apps/admin/routes.py`,
  `scaffold/apps/admin/templates/admin/bia_recovery_options.html` (new),
  `scaffold/apps/admin/templates/admin/users.html`,
  `scaffold/translations/en.json`, `scaffold/translations/nl.json`,
  `tests/test_admin_bia_recovery_options.py` (new)
- **Description:**
  - One page with both lists and actions to add, rename and delete a value. Use
    the SSP options page as the example, without the status and description.
  - Ask for confirmation before deleting.
  - Require the admin role, a fresh login and a CSRF token.
  - Reject values without a key and duplicates by key, with a clear message.
  - Write `bia_recovery_option_created`, `_updated` and `_deleted` to the audit
    log, with the old and new label.
  - Explain on the page that values already stored in BIAs do not change.
  - Link the page next to the BIA tiers in the admin navigation.
  - Add a test that every new admin text exists in both languages.
- **Depends on:** Task 2
- **Acceptance:** Admins can add, rename and delete values in both lists; other
  users are refused. "60 minutes" is refused next to "1 Hour", as are "as soon as
  possible" and "immediate". Renaming "1 Hour" to "1 uur" works. Deleting a value leaves stored
  BIA values unchanged.
- **Evidence:** The new admin tests pass, including the translation test.

### Integration & Polish

#### Task 5: Full check, documentation and version
- **Estimate:** ~55 lines
- **Files:** `README.md`, `docs/models.md`, `docs/history.md`, `pyproject.toml`,
  `specs/20261217-082705-description-configurable-default/release-notes.md` (new)
- **Description:**
  - Test together: a value added on the admin page appears on both availability
    pages, and a deleted value is then treated as an old value.
  - Document the table, the working-day rule and the save rule, and add the admin
    page to the README.
  - Set the version to 2026.12.3, or the next free number.
  - Release notes: the migration, stored working days that were counted as weeks,
    working days that are always "manual" next to a tier goal, and the required
    replacement of old values. Also mention that
    `update_availability` now accepts only list values.
  - Run the full test suite and `graphify update .`.
- **Depends on:** Tasks 3 and 4
- **Acceptance:** The combined scenario works in the running app in English and
  Dutch. The documentation matches the behaviour.
- **Evidence:** The full test suite passes, and the result of the check in the
  running app is recorded in the release notes.

## Notes

- `update_availability` is a JSON endpoint that no page in the app calls. It is
  tested and can be used by scripts, so it stays and follows the same rules.
- Deferred: usage count, checks between values (RTO longer than MTD),
  active/inactive status, manual sorting, separate lists for MTD, RTO
  and RPO, translated values, bulk conversion, and list checks on CSV/SQL import.

## Progress

- [x] Task 1: Read working days and compare values
- [x] Task 2: Table and default values
- [ ] Task 3: Dropdowns on the availability forms
- [ ] Task 4: Admin page for the lists
- [ ] Task 5: Full check, documentation and version
