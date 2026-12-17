---
type: decision
id: 20261217-0930-recovery-options-checklist-resolutions
date: 2026-12-17
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/bia/models/__init__.py
  - scaffold/apps/bia/forms.py
  - scaffold/apps/bia/routes.py
  - scaffold/apps/admin/routes.py
tags: [bia, availability, admin, checklist]
participants: [Ferry Stelte, Claude]
---

# Recovery options: checklist resolutions

## Context

The requirements checklist `checklists/general.md` left 14 of 22 points open.
The engineer accepted all proposed answers.

## Decision

### Saving values

- **CHK011, working days and tier goals:** a value in working days never equals a
  tier goal. "5 working days" with a 5-day goal is stored as chosen and reported
  as `manual`. This applies to saving and to `recovery_source`. It replaces the
  consequence in [[20261217-0835-working-day-counts-as-24-hours]] that such a
  choice would follow the tier. Working days still count as 24 hours when the
  summary export looks for the lowest value.
- **CHK008, "Not set":** a valid choice, so nobody has to invent a value. With a
  tier goal, RTO/RPO offer "Follow tier" instead.
- **CHK004, `update_availability`:** stays, with the same rules as the pages.
- **CHK018, list changes while a form is open:** a value that is no longer in the
  list is rejected with a message that says so. The user's other choices are
  kept.

### Admin page

- **CHK005:** deleting a value asks for confirmation.
- **CHK006:** no usage count.
- **CHK010:** any number with a known unit is allowed, including months and
  decimals. Words without a number, such as "immediate", are not.
- **CHK017:** a list may be empty. The form then offers only "Not set" or "Follow
  tier".

### Display

- **CHK009:** values of equal length are ordered with calendar time before
  working days.
- **CHK012:** "Follow tier (4 h)" next to "4 Hours" is accepted. Tier goals keep
  their notation.
- **CHK013:** the decimal comma in the MASL defaults is accepted. Admins can
  rename the labels.
- **CHK019:** the summary export shows equal MASL values once, so "99.9%" and
  "99,9%" give one entry: the first in text order.
- **CHK021:** the old value and the error are linked to their dropdown with
  `aria-describedby`, and a field with an error gets `aria-invalid`.

### Out of scope

- **CHK020:** the form does not check whether values fit together, such as an RTO
  that is longer than the MTD.

## Consequences

- ✅ A choice in working days never disappears.
- ⚠️ Stored working days on a component with a tier goal are always reported as
  "manual".

## Related Decisions

- [[20261217-0829-legacy-recovery-values-replaced-on-save]]
- [[20261217-0840-recovery-options-single-label-two-lists]]
- [[20261217-0850-preselect-equivalent-recovery-option]]
- [[20261021-1655-tier-goal-prefills-component-rto-rpo]]
