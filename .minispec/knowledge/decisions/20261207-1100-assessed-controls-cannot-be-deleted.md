---
type: decision
id: 20261207-1100-assessed-controls-cannot-be-deleted
date: 2026-12-07
status: accepted
supersedes: 20261207-1045-control-deletion-recalculates-or-resets-residual
superseded_by: null
impacts:
  - scaffold/apps/admin/routes.py
  - scaffold/translations/
tags: [csa, control, residual, evidence]
participants: [Ferry Stelte, Claude]
---

# A control that has self-assessments (CSAs) cannot be deleted

## Context

Decision 20261207-1045 assumed that deleting an assessed control works. It does
not: SQLAlchemy sets `csa_assessments.template_id` to NULL, which the column does
not allow, and the admin gets a server error. A control can therefore only be
deleted once its assessments are gone.

## Options Considered

- **A: block the deletion with a clear message (chosen).**
- B: delete the assessments along with the control, then recalculate: rejected.
  One click, or one bulk delete, could erase reviewed evidence.

## Decision

- A control with any CSA, whatever its mode or status, is not deleted. The
  message says to delete its assessments first.
- A bulk delete skips these controls, names them and deletes the others.
- Deleting a control does not recalculate residuals. Deleting its last reviewed
  D/E/OE assessment already brought its reduction to 0
  (20261207-1101).

## Consequences

- ✅ CSA evidence never disappears as a side effect.
- ✅ No recalculation or reset code is needed for deleting a control.
- ⚠️ An admin needs an extra step to delete an assessed control.
- ⚠️ Maturity assessments, including approved versions, are still deleted along
  with the control. That is how the maturity module works today, and this decision
  does not change it.

## Related Decisions

- [[20261207-1101-residual-follows-removed-evidence]]
