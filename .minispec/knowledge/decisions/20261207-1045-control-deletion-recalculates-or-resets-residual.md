---
type: decision
id: 20261207-1045-control-deletion-recalculates-or-resets-residual
date: 2026-12-07
status: superseded
supersedes: null
superseded_by: 20261207-1100-assessed-controls-cannot-be-deleted
impacts:
  - scaffold/apps/admin/routes.py
  - scaffold/apps/risk/services.py
  - scaffold/apps/threat/services.py
tags: [csa, control, threat, risk, residual]
participants: [Ferry Stelte, Claude]
---

# Deleting a control recalculates the residual, or resets it to the inherent value

## Context

Deleting a control (singly or in bulk) removes its links to threat scenarios and
risks without a recalculation. If no other linked control has a CSF function, the
residual becomes manual again (20261129-1310) and keeps the old reduced value.

## Options Considered

- **A: recalculate, and reset when no control with a function is left (chosen).**
- B: only recalculate when another control with a function is left: rejected.
  The residual stays too low when the only such control is deleted.
- C: leave control deletion out: rejected. It is the same error by another route.

## Decision

When a control with a function is deleted:

- If another linked control has a function, the residual is recalculated from the
  remaining controls.
- If none has, the residual is set to the inherent likelihood and impact. The
  fields are manual from then on.

Deleting a control without a function changes no residual.

## Consequences

- ✅ Deleting a control never leaves a reduction without evidence.
- ✅ Residuals that were already manual are not touched.
- ⚠️ The linked records must be found before the control is deleted.
- ⚠️ Records whose only control with a function was deleted before this change
  cannot be repaired automatically: they look the same as manual residuals.

## Related Decisions

- [[20261129-1310-control-residual-computed-when-functional-controls-linked]]
- [[20261207-1039-stale-residuals-repaired-during-upgrade]]
