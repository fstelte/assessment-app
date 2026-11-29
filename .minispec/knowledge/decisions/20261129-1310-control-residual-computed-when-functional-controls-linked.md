---
type: decision
id: 20261129-1310-control-residual-computed-when-functional-controls-linked
date: 2026-11-29
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/threat/forms.py
  - scaffold/apps/threat/routes.py
  - scaffold/apps/threat/templates/threat/
  - scaffold/apps/risk/forms.py
  - scaffold/apps/risk/routes.py
  - scaffold/apps/risk/templates/risk/form.html
tags: [threat, risk, residual, ux]
participants: [Ferry Stelte, Claude]
---

# The residual is computed when a control with a function is linked; otherwise it stays manual

## Context

Today the residual likelihood and impact are picked by hand on the threat
scenario form and on the risk form. Existing records hold manual residuals.

## Options Considered

- **A: computed only when a linked control has a function (chosen).**
- B: always computed (residual = inherent when no control qualifies): rejected.
  Every existing manual residual would be silently overwritten on the next save.

## Decision

- If at least one linked control has a CSF function, both residual values are
  computed (20261129-1305). The residual fields are then read-only, and the
  form shows a breakdown: the strongest likelihood control and the strongest
  impact control, each with its function, its D/E/OE level and its reduction.
- If no linked control has a function, the residual fields stay manual,
  exactly as today.
- A risk synced from a threat scenario (`ThreatScenario.risk_id`) takes its
  residual from the scenario through the existing sync. Only a standalone risk
  computes a residual from its own `Risk.controls`. This keeps one source for
  the residual of a synced risk.
- The risk's `mitigated` flag keeps its meaning: the residual only counts
  towards the actual score once the risk is mitigated (20261118-0800).

## Consequences

- ✅ No data loss on records that have no controls with a function.
- ✅ The user sees why the residual is what it is.
- ⚠️ Two modes (computed and manual) on the same form, so the UI has to make
  clear which one applies.

## Related Decisions

- [[20261129-1300-control-reduction-computes-residual]]
- [[20261129-1311-control-residual-recalc-on-save-and-review]]
