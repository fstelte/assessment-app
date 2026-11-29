---
type: decision
id: 20261129-1300-control-reduction-computes-residual
date: 2026-11-29
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/threat/services.py
  - scaffold/apps/risk/services.py
  - scaffold/apps/risk/models.py
tags: [threat, risk, csa, residual]
participants: [Ferry Stelte, Claude]
---

# Control reduction computes the residual, inherent values stay as entered

## Context

Controls linked to a threat scenario or risk should lower likelihood (Govern,
Identify, Protect, Detect) or impact (Respond, Recover), by an amount taken from
the control's D/E/OE self-assessment. Threat scenarios and risks already have
inherent likelihood/impact and optional residual likelihood/impact, and the
scenario syncs both into its linked risk.

## Options Considered

- **A: compute the residual (chosen).** Residual = inherent minus the control
  reduction.
- B: only suggest a residual and let the user override it: rejected. The
  number can drift away from the CSA evidence.
- C: lower the inherent values: rejected. The "before controls" score is
  lost, and every re-save would subtract again unless the original is stored
  separately.

## Decision

The inherent likelihood/impact stay as the user enters them. The residual
likelihood/impact are derived from the inherent values and the linked
controls' function and D/E/OE outcome.

## Consequences

### Positive
- ✅ Reuses the existing residual fields, the scoring and the threat → risk sync.
- ✅ The inherent and residual scores together show what the controls achieve.

### Negative
- ⚠️ The residual now depends on CSA data that changes over time, so we need
  a rule for when it is recalculated (see the follow-up decisions).

## Related Decisions

- [[20261129-1301-control-reduction-floor-at-lowest-level]]
- [[20261128-1918-csa-deoe-one-yes-no-per-aspect]]
