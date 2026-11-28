---
type: decision
id: 20261128-1917-csa-mode-chosen-per-assessment
date: 2026-11-28
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/csa/models/assessment.py
  - scaffold/apps/csa/forms/assessment.py
  - scaffold/apps/csa/routes.py
tags: [csa, assessment-mode]
participants: [Ferry Stelte, Claude]
---

# The CSA assessment mode is chosen per assessment

## Context

CSA gets a second way to assess a control: Design, Existence (implementation)
and Operating Effectiveness (D/E/OE), each marked yes or no, alongside the
existing standard mode (design / operation / monitoring & improvement,
green/amber/red per question). Someone has to pick which mode applies.

## Options Considered

- **A: per assessment, chosen when starting or assigning (chosen).**
- B: per template/control, set by an admin: rejected. There is no template
  editor today (templates come from the control importer), and the same control
  may need either mode at different times.
- C: one global setting: rejected. It is too coarse, and switching it would
  change how existing assessments are read.

## Decision

- `Assessment` stores its mode. Existing rows keep the current mode.
- The start and assign forms offer the mode. The current mode is the default.
- Templates and controls are unchanged.
- The existing mode is called `standard`, not `maturity`. The name
  `maturity` is already taken by `scaffold/apps/maturity` (CMMI maturity
  assessments on the same CSA controls), and reusing it would confuse users
  and developers.

## Consequences

### Positive
- ✅ No change to controls, templates or the importer.
- ✅ Both modes can be used for the same control.

### Negative
- ⚠️ Every view of an assessment (detail, export, overview, dashboard) has to
  branch on the mode.

## Related Decisions

- [[20261128-1918-csa-deoe-one-yes-no-per-aspect]]
