---
type: decision
id: 20261207-1101-residual-follows-removed-evidence
date: 2026-12-07
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/csa/routes.py
  - scaffold/apps/admin/routes.py
  - scaffold/apps/risk/services.py
tags: [csa, threat, risk, residual, audit]
participants: [Ferry Stelte, Claude]
---

# The residual is also recalculated when evidence or a function is removed

## Context

Decision 20261129-1311 recalculates residuals on save, on review and when a
function changes. Two cases were missed, and both leave the residual too low:

- A reviewed D/E/OE assessment is deleted: nothing is recalculated.
- An admin clears a control's function and no other linked control has one: the
  residual becomes manual (20261129-1310) and keeps the reduced value.

## Decision

- Deleting a reviewed D/E/OE assessment recalculates the linked records in the
  same transaction. The next newest reviewed D/E/OE assessment of the control
  counts. If there is none, the control's reduction is 0.
- Clearing a function recalculates as before. If no linked control has a function
  any more, the residual is set to the inherent likelihood and impact, and is
  manual from then on.

A recalculation never reopens a closed risk. If a scenario's linked risk is closed,
the scenario is updated and the sync to the risk is skipped. This also applies to a
recalculation after a review, which could reopen such a risk until now.

This adds to 20261129-1311 and does not replace it.

## Consequences

- ✅ Deleting an assessment or clearing a function no longer leaves a reduction
  without evidence.
- ⚠️ Unlinking the last control with a function on a form still keeps the lowered
  residual. That is deliberate: it is the starting point for manual entry.
- ⚠️ Both actions can reset a risk owner's approval, as a review already can.
- ⚠️ Clearing a function by mistake and setting it again gives the computed
  residual back, but not a reset approval.

## Related Decisions

- [[20261129-1310-control-residual-computed-when-functional-controls-linked]]
- [[20261129-1311-control-residual-recalc-on-save-and-review]]
- [[20261207-1039-stale-residuals-repaired-during-upgrade]]
- [[20261207-1100-assessed-controls-cannot-be-deleted]]
