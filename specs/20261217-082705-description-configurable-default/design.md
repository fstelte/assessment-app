---
feature: 20261217-082705-description-configurable-default
status: planned
created: 2026-12-17
decisions:
  - 20261217-0829-legacy-recovery-values-replaced-on-save
  - 20261217-0835-working-day-counts-as-24-hours
  - 20261217-0840-recovery-options-single-label-two-lists
  - 20261217-0850-preselect-equivalent-recovery-option
  - 20261217-0930-recovery-options-checklist-resolutions
---

# Configurable values for MTD, RTO, RPO and MASL Design

## Overview

MTD, RTO, RPO and MASL change from free text to dropdowns on both availability
pages. The choices come from two lists that admins manage, filled with default
values. Existing values stay as they are until a component's availability form
is saved; each value must then be a choice from the list.

## User Stories

- As a BIA author, I want to choose recovery values from a list so that BIAs use
  the same values.
- As a BIA author, I want to see the old value when it is not in the list so
  that I can choose a suitable replacement.
- As an admin, I want to change the lists so that they match our organisation's
  policy.

## Default values

| List | Used by | Values |
|---|---|---|
| Durations | MTD, RTO, RPO | 0 Hours, 1 Hour, 2 Hours, 4 Hours, 8 Hours, 1 working day, 2 working days, 5 working days, 1 week, 2 weeks |
| Service levels | MASL | 99,9%, 99,8%, 99,5%, 99%, 98%, 95%, 90% |

## Data Model

New model `RecoveryOption` in `scaffold/apps/bia/models/__init__.py`, table
`bia_recovery_options`:

| Column | Type | Notes |
|---|---|---|
| `id` | Integer | Primary key |
| `kind` | String | `duration` or `service_level` |
| `label` | String(255) | Unique together with `kind` |

- One Alembic migration (after `20261208_0001`) creates the table and inserts
  the defaults. The downgrade drops the table.
- `bia_availability_requirements` does not change. It keeps storing text.
- The order is computed: durations from short to long, service levels from high
  to low. At equal length, calendar time comes before working days.

## Components

### Value comparison (BIA models)

- `parse_duration_seconds` reads working days as 86400 seconds each: `working
  day(s)`, `business day(s)`, `werkdag`, `werkdagen`. Today "1 working day" is
  read as 1 week.
- A new helper returns a comparison key for a label, or nothing when the whole
  text is not a valid value. For durations the key is the number of seconds plus
  whether it is in working days. For MASL it is the number, from 0 to 100.
- The key is used to preselect values, reject duplicates and validate labels.
- A value in working days never equals a tier goal, when saving and in
  `recovery_source`.
- The summary export shows equal MASL values once, so "99.9%" and "99,9%" give
  one entry.

### Availability forms (both pages)

| Stored value | What the form shows |
|---|---|
| Empty, or RTO/RPO equal to the tier goal | "Follow tier (4 h)" for RTO/RPO with a tier goal, otherwise "Not set" |
| Equivalent to a list value | That list value, selected |
| Anything else | "Current value: ..." and "Choose a value", which cannot be saved |

- "Follow tier" or "Not set" is always a valid choice and is stored as empty.
- The server rejects any value that is not in the list, not only the page. If an
  admin removed the value while the form was open, the message says so and the
  user's other choices are kept.
- With an empty list, only "Follow tier" or "Not set" remains.
- The old value and the error are linked to the dropdown with `aria-describedby`;
  a field with an error gets `aria-invalid`.
- Choosing a value equal to the tier goal is still stored as empty, so the
  component follows the tier. A value in working days is stored as chosen and
  marked "manual". The tier hint and "manual" marker stay.
- Both pages use the same code to fill and save the fields.
- The JSON endpoint `update_availability`, which no page calls, follows the same
  rules: it rejects values outside the lists and requests with a missing field.

### Admin page

- One page with both lists, linked from the admin navigation next to the BIA
  tiers. It follows the SSP options page: admin role and fresh login
  required.
- Admins can add, rename and delete values. Deleting asks for confirmation.
- Durations are any number with a known unit, including months and decimals.
  Words without a number, such as "immediate", are rejected.
- A value is rejected when it cannot be read ("as soon as possible") or
  duplicates another value in the same list ("60 minutes" next to "1 Hour").
- Each change is written to the audit log with the old and new label.
- The page explains that changes do not alter values already stored in BIAs.

## Not included

- Active/inactive status, manual sorting, and separate lists for MTD, RTO and RPO
- Translated list values
- Bulk conversion of existing values
- A count of the components that use a value
- Checks on whether values fit together, such as an RTO longer than the MTD
- Changes to CSV/SQL import, incident plan fields or tier goal settings; imports
  can still bring in values outside the lists

## Constitution check

- **Ownership:** model and form logic in the BIA module, admin page in the admin
  module.
- **Security and audit:** only admins change the lists. Who can edit a BIA does
  not change.
- **Localization:** all new interface text in `en.json` and `nl.json`.
- **Migration:** one new table; no change to existing data.
- **Documentation:** `README.md`, `docs/history.md`, `docs/models.md`, release notes, and
  version 2026.12.3 (or the next free number when released).

## Validation

- **Parser:** working days in both languages; existing durations unchanged.
- **Matching:** "4 h" selects "4 Hours"; "5 days" does not select "5 working
  days"; "99.5%" selects "99,5%"; "-" selects nothing.
- **Forms, both pages:** an unmatched old value blocks saving and stays stored;
  saving with a list value works; a forged or deleted value is rejected; "Follow
  tier" stores empty; "5 working days" with a 5-day goal stays stored.
- **Admin:** add, rename, delete, duplicate, unreadable value, non-admin access,
  audit entries.
- **Migration:** upgrade inserts 17 values; downgrade works.

## Behaviour changes for the release notes

- Working days already stored as free text were counted as weeks. Summary
  exports and "manual" markers can change for those components.
- Values in working days are always marked "manual" when there is a tier goal.
- Changing one availability field can require replacing other old values on the
  same component.

## Open Questions

None.
