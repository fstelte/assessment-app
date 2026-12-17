---
type: decision
id: 20261217-0829-legacy-recovery-values-replaced-on-save
date: 2026-12-17
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/bia/forms.py
  - scaffold/apps/bia/routes.py
  - scaffold/apps/bia/templates/bia/manage_item_availability.html
  - scaffold/apps/bia/templates/bia/manage_component_availability.html
tags: [bia, availability, mtd, rto, rpo, masl]
participants: [Ferry Stelte, Claude]
---

# Existing MTD/RTO/RPO/MASL values stay until the availability form is saved

## Context

MTD, RTO, RPO and MASL are free text today. They become dropdowns with an
admin-configurable list. Existing values may not be in that list.

## Options Considered

### Option A: a listed value must be chosen on save (chosen)
- ✅ Old values disappear over time.
- ❌ Changing one field also means replacing the other old values on that
  component.

### Option B: the old value stays available as an extra, preselected choice
- ✅ Nobody is blocked by a field they did not come to change.
- ❌ Old values can stay forever.

## Decision

We chose **Option A**. If a stored value is not in the list, the form shows
"Current value: ..." with nothing selected, and cannot be saved until a choice
is made for that field.

Stored values are not migrated. Overviews and exports keep showing them until
that component's availability form is saved. Editing other parts of the BIA does
not trigger the check.

"Not set" (MTD, MASL, and RTO/RPO without a tier goal) and "Follow tier"
(RTO/RPO with a tier goal) count as valid choices, confirmed in
[[20261217-0930-recovery-options-checklist-resolutions]].

## Related Decisions

- [[20261021-1655-tier-goal-prefills-component-rto-rpo]]
