---
type: decision
id: 20261128-1935-csa-deoe-overview-badge
date: 2026-11-28
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/csa/templates/csa/assessments/overview.html
  - scaffold/apps/csa/routes.py
tags: [csa, assessment-mode, ux]
participants: [Ferry Stelte, Claude]
---

# The assessments overview shows a compact D/E/OE outcome for D/E/OE assessments

## Context

Managers use `/csa/assessments/overview` to track assessments. With a second
mode, they need to see which mode an assessment uses and, for D/E/OE, the
outcome, without opening every assessment.

## Options Considered

- **A: a compact D · E · OE badge set in the overview (chosen).**
- B: no overview change, only the detail page: rejected by the engineer during
  the scope challenge.

## Decision

- The overview table gets one extra column, "Outcome".
- For D/E/OE assessments it shows three small pills, D / E / OE (NL: O / B / W),
  each green (yes), red (no) or grey (not answered). Each pill also shows a
  ✓ / ✗ / – glyph, so colour is not the only signal. The visible text is
  `aria-hidden`. Screen readers get an `sr-only` text ("Design: Yes"), and mouse
  users get the same text as a `title`. `sr-only` replaced the planned
  `aria-label`, because screen readers often ignore `aria-label` on a plain
  `<span>` that has no role.
- For standard assessments the cell shows the mode label "Standard" in muted
  text. The standard mode gets no summary, to stay in scope.
- Data comes from `Assessment.responses`, loaded with `selectinload` in
  `overview_assessments()` (no N+1).
- The dashboard is unchanged.

## Consequences

### Positive
- ✅ The mode and the D/E/OE outcome are visible at a glance.

### Negative
- ⚠️ The overview shows an outcome for one mode only. A standard summary is a
  possible follow-up.

## Related Decisions

- [[20261128-1925-csa-deoe-stored-as-responses-with-bool]]
