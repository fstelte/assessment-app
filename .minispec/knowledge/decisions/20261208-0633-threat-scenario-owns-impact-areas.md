---
type: decision
id: 20261208-0633-threat-scenario-owns-impact-areas
date: 2026-12-08
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/threat/models.py
  - scaffold/apps/threat/forms.py
  - scaffold/apps/threat/routes.py
  - scaffold/apps/threat/services.py
  - scaffold/apps/risk/forms.py
  - scaffold/apps/risk/routes.py
tags: [risk, threat, sync, impact-areas]
participants: [Ferry Stelte, Claude]
---

# Threat scenarios own the impact areas of their linked risk

## Context

A risk has impact areas (operational, financial, regulatory, human safety,
privacy). A threat scenario has none, only C/I/A, an impact description and an
impact score. The sync therefore creates risks without impact areas, and
someone has to pick them by hand on `/risk/<id>/edit`.

## Options Considered

- **A: Add the same five impact areas to the scenario and sync them (chosen).**
- B: Show the scenario's C/I/A on the risk instead. Rejected because threat
  risks and manual risks would then use different classifications.
- C: Derive impact areas from C/I/A. Rejected because the mapping is guesswork:
  C/I/A names the security property that is hit, not the part of the business
  that suffers.

## Decision

Impact areas are chosen on the threat scenario, from the same five values the
risk module uses. The sync copies them to the linked risk, where they are
read-only like the other sync-managed fields.

## Consequences

### Positive
- ✅ The scenario stays the single source of truth for a linked risk.
- ✅ Dashboards, API and exports keep one classification.

### Negative
- ⚠️ Needs a migration and an extra field on the scenario form.
- ⚠️ Areas already chosen on existing linked risks need handling.

## Related Decisions

- [[20261118-0830-risk-residual-checklist-gap-resolutions]]
- [[20261119-0741-threat-synced-risk-components-read-only-list]]
