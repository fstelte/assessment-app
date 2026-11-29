---
type: decision
id: 20261129-1305-control-reduction-calculation
date: 2026-11-29
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/csa/services/
  - scaffold/apps/threat/services.py
  - scaffold/apps/risk/services.py
tags: [csa, threat, risk, residual, deoe]
participants: [Ferry Stelte, Claude]
---

# How a control's reduction is calculated

## Context

A control lowers likelihood (Govern, Identify, Protect, Detect) or impact
(Respond, Recover) by 0, 1 or 2, depending on its D/E/OE self-assessment. Three
things were still open: what happens with odd yes/no combinations (the aspects
are answered independently, see 20261128-1926), which assessment counts, and how
several controls combine.

## Options Considered

**Mapping**
- **Cascade (chosen):** count the "yes" answers from Design onward and stop at
  the first "no".
- Count only E and OE, ignoring D: rejected, because it rewards controls that
  were never designed.

**Source assessment**
- **The latest *reviewed* D/E/OE assessment of the control (chosen).**
- The latest submitted or reviewed one: rejected. An unchecked self-assessment
  would lower the risk.

**Combination of several controls on the same axis**
- **Take the strongest single control, max 2 (chosen).**
- Sum them with only the floor as a limit: rejected. Linking many weak controls
  would wipe out the risk.
- Sum them and cap at 2: rejected. Two weak controls are not worth one fully
  effective control.

## Decision

Per control:

| Design | Existence | OE | Reduction |
|---|---|---|---|
| yes | yes | yes | 2 |
| yes | yes | no / unanswered | 1 |
| yes | no / unanswered | any | 0 |
| no / unanswered | any | any | 0 |

- Source: the newest `Assessment` with `mode = deoe` and `status = reviewed`
  (by `reviewed_at`) on any template of the control. If there is none, or
  only standard-mode assessments, the reduction is 0.
- A control without a function gives 0.
- Per scenario or risk:
  `likelihood_reduction = max(reduction of linked GV/ID/PR/DE controls, default 0)`
  and `impact_reduction = max(reduction of linked RS/RC controls, default 0)`.
- `residual = max(1, inherent - reduction)` (see 20261129-1301).

## Consequences

### Positive
- ✅ Only evidence approved by a reviewer lowers risk (constitution II).
- ✅ It is hard to game by linking many controls.
- ✅ The result is predictable and simple to explain in the UI ("strongest
  Protect control: X, D+E+OE → −2").

### Negative
- ⚠️ Defence in depth (several good controls) brings no extra reduction.
- ⚠️ Standard-mode assessments never reduce risk. A control needs a D/E/OE
  assessment first.

## Related Decisions

- [[20261129-1300-control-reduction-computes-residual]]
- [[20261129-1301-control-reduction-floor-at-lowest-level]]
- [[20261128-1926-csa-deoe-aspects-independent-with-hint]]
