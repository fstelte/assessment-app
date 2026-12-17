---
type: decision
id: 20261217-0835-working-day-counts-as-24-hours
date: 2026-12-17
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/bia/models/__init__.py
  - scaffold/apps/admin/forms.py
tags: [bia, availability, duration, parser]
participants: [Ferry Stelte, Claude]
---

# A working day counts as 24 hours when durations are compared

## Context

`parse_duration_seconds` converts durations to seconds for the summary export
(lowest value) and for the RTO/RPO comparison with the tier goal. It looks only
at the first letter of most units, so "1 working day" is read as 1 week. The new
default list contains 1, 2 and 5 working days.

## Options Considered

### Option A: 24 hours (chosen)
- ✅ Keeps the list in order: 8 hours < 1 working day < 2 working days
  < 5 working days < 1 week.
- ❌ "1 working day" equals a tier goal of 1 day (changed later, see
  Consequences).

### Option B: 8 hours
- ✅ Matches the number of hours worked.
- ❌ Equals "8 hours", and makes recovery look faster than it is.

### Option C: admins set the duration per list value
- ✅ Works for any label.
- ❌ Extra field; a wrong number silently skews comparisons.

## Decision

We chose **Option A**. `parse_duration_seconds` recognises working days (English
and Dutch) as 86400 seconds each, before the single-letter unit match. The
duration comes from the label, and the admin page rejects a duration label that
cannot be parsed.

## Consequences

- ✅ Working days already stored as free text are also compared correctly.
- ⚠️ Summary exports and tier markers can change for those stored values. Note
  this in `docs/history.md`.
- A value in working days never equals a tier goal, so the choice stays visible.
  See [[20261217-0930-recovery-options-checklist-resolutions]].

## Related Decisions

- [[20261021-1730-rto-rpo-prefill-checklist-gap-resolutions]]
- [[20261217-0829-legacy-recovery-values-replaced-on-save]]
