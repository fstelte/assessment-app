---
type: decision
id: 20261217-0840-recovery-options-single-label-two-lists
date: 2026-12-17
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/bia/models/__init__.py
  - scaffold/apps/admin/routes.py
  - scaffold/apps/admin/forms.py
  - migrations/versions/
tags: [bia, availability, admin, i18n]
participants: [Ferry Stelte, Claude]
---

# Recovery options have one label and live in two lists

## Context

The app is bilingual (English, Dutch). MTD, RTO, RPO and MASL are stored as text
that goes directly into overviews, exports, CSV and incident plans.

## Options Considered

### Option A: one label for everyone (chosen)
- ✅ Same approach as SSP options; stored text stays readable everywhere.
- ✅ An organisation can rename the values in its own language.
- ❌ Dutch users see English labels until an admin renames them.

### Option B: separate English and Dutch labels
- ✅ Everyone sees their own language in the dropdown.
- ❌ Every overview, export, CSV import and incident plan must translate too.

## Decision

We chose **Option A**. A component keeps storing the chosen label as text in
the existing columns, not a reference to the option.

There are two lists: one for durations, shared by MTD, RTO and RPO, and one for
service levels (MASL).

## Related Decisions

- [[20261217-0829-legacy-recovery-values-replaced-on-save]]
- [[20261217-0835-working-day-counts-as-24-hours]]
