# Release notes: choose MTD, RTO, RPO and MASL from a list

Version `2026.12.3`.

## What's new

- **Dropdowns instead of text fields.** On both availability pages of a BIA, MTD, RTO,
  RPO and MASL are now chosen from a list.
- **Default values.**
  - MTD, RTO and RPO: 0, 1, 2, 4 and 8 hours; 1, 2 and 5 working days; 1 and 2 weeks.
  - MASL: 99,9%, 99,8%, 99,5%, 99%, 98%, 95% and 90%.
- **Admins manage the lists** at `/admin/bia/recovery-options`, linked from the
  administration page next to the availability tiers. They can add, rename and delete
  values. Each value has one label, which is shown in every language.
- **"Follow tier" is a choice.** For RTO and RPO with a tier goal, the first choice is
  for example "Follow tier (4 h)". Otherwise it is "Not set".

## Existing values

Existing values stay as they are in BIAs, overviews, exports and incident plans. What
happens when someone opens the availability form depends on the value:

- **It means the same as a list value**, for example "60 min" and "1 Hour": the list
  value is selected. Saving replaces the old text.
- **It does not:** the form shows the current value, and a new one must be chosen before
  the form can be saved. This applies to all four fields, also when only one of them
  needs a change.

The same happens with values that an admin later renames or deletes.

## Who can do what

Only admins can change the lists, after a recent login. Adding, renaming and deleting a
value is in the audit log (`bia_recovery_option_created`, `_updated` and `_deleted`).
Who can edit a BIA does not change.

## Behaviour changes to be aware of

- **Working days are now read correctly.** "1 working day" was counted as 1 week. It now
  counts as 24 hours. The lowest values in the availability summary can change for BIAs
  that already contain working days.
- **Working days are always marked "manual" when there is a tier goal**, also when the
  length is the same. "5 working days" is not the same as "5 days".
- **The availability summary shows equal MASL values once**, for example "99.9%" and
  "99,9%".
- **`POST /bia/update_availability/<component_id>` only accepts values from the lists**
  and needs all four fields. No page in the app uses this endpoint, but a script might.

## Upgrade

- Migration `20261217_0001` adds the table `bia_recovery_options` with the default
  values. Existing data does not change.
- A downgrade removes the table, including values that admins added. Values stored in
  BIAs stay.
- No settings or environment variables.

## Known limitations and follow-ups

- CSV and SQL imports can still bring in values that are not in the lists.
- The form does not check whether values fit together, such as an RTO that is longer
  than the MTD.

This existed before this release:

- Several pages with a delete button do not ask for confirmation, because the content
  security policy blocks the script for it. This was confirmed on `/admin/ssp-options`;
  other pages use the same code. The new page does ask.

## Verification

- **In the running app** (Edge, temporary SQLite database, English and Dutch): the admin
  page, both availability pages, replacing an old value, and a value that is added and
  later deleted.
- **Automated tests:** all 60 test files were run. There are no new failures
  compared with the code before this feature. 66 tests fail with and without it on the
  development computer.
- **PostgreSQL:** the migration was not run on PostgreSQL. Only its SQL was generated and
  reviewed. Run it on a test environment before production.
