---
type: decision
id: 20261129-1311-control-residual-recalc-on-save-and-review
date: 2026-11-29
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/csa/routes.py
  - scaffold/apps/threat/services.py
  - scaffold/apps/risk/services.py
tags: [csa, threat, risk, residual, audit]
participants: [Ferry Stelte, Claude]
---

# The residual is recalculated on save and when a D/E/OE assessment is reviewed

## Context

The computed residual depends on CSA results, which change on their own: a new
D/E/OE assessment gets reviewed. Several other parts read the stored residual
columns: the risk approval fingerprint, the actual score, sorting and exports.

## Options Considered

- **A: on save, and on CSA review (chosen).**
- B: on save only: rejected. The residual goes stale after a review.
- C: computed live and never stored: rejected. It breaks the approval
  fingerprint, sorting and filters, and exports that read the stored columns.

## Decision

- Saving a threat scenario or a standalone risk recalculates its residual.
- When a D/E/OE assessment moves to `reviewed`, every threat scenario and
  standalone risk that links the assessment's control is recalculated. Each
  changed scenario is synced to its risk as usual. Every change is audited,
  with the assessment id as the trigger.
- Changing a control's function (admin edit or import) recalculates the linked
  records in the same way.

## Consequences

- ✅ The residual follows the evidence.
- ⚠️ A residual change is a material change (`APPROVAL_MATERIAL_FIELDS`), so a
  CSA review can reset a risk owner's approval. That is intended (the risk
  picture changed), and the audit trail records why.
- ⚠️ A review of a widely used control touches many records in one request.
  This is fine at the current data volumes. Revisit it if it becomes slow.

## Related Decisions

- [[20261118-1039-risk-approval-scope-and-reset]]
- [[20261129-1310-control-residual-computed-when-functional-controls-linked]]
