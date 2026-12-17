---
type: decision
id: 20261217-0850-preselect-equivalent-recovery-option
date: 2026-12-17
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/bia/models/__init__.py
  - scaffold/apps/bia/routes.py
  - scaffold/apps/bia/forms.py
  - scaffold/apps/admin/routes.py
tags: [bia, availability, mtd, rto, rpo, masl]
participants: [Ferry Stelte, Claude]
---

# An existing value that means the same as a list value is preselected

## Context

Stored values that are not in the list must be replaced on save
([[20261217-0829-legacy-recovery-values-replaced-on-save]]). Many of them only
differ in spelling, such as "4 h" and "4 Hours".

## Options Considered

### Option A: preselect the equivalent list value (chosen)
- ✅ Users only choose when there is no equivalent.
- ❌ Saving rewrites the old text to the list label.

### Option B: exact text only
- ✅ Simpler.
- ❌ Users reselect nearly every old value, even when nothing changes.

## Decision

We chose **Option A**, with limits so that a match never changes the meaning:

- **The whole text must be a number and a unit.** "4 hours during office hours",
  "-" and "none" do not match anything. `parse_duration_seconds` itself is more
  lenient and is not enough for this check.
- **Working days only match working days.** They count as 24 hours in
  comparisons, but "5 days" is not preselected as "5 working days".
- **MASL** matches on the number, with `.` or `,` and an optional `%`.

The same comparison decides whether a new list value is a duplicate, so a stored
value can match at most one list value.

List values have no active/inactive status. Components store the label as text,
so a deleted or renamed value is handled like any other existing value.

## Related Decisions

- [[20261217-0835-working-day-counts-as-24-hours]]
- [[20261217-0840-recovery-options-single-label-two-lists]]
