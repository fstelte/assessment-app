---
type: decision
id: 20261208-0641-threat-impact-areas-json-columns-and-gates
date: 2026-12-08
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/threat/models.py
  - scaffold/apps/risk/services.py
  - migrations/versions/
tags: [risk, threat, pasta, impact-areas, data-model, api]
participants: [Ferry Stelte, Claude]
---

# Threat impact areas are JSON lists, with a publish gate and a tolerant API

## Context

Scenarios and PASTA conclusions both need to store impact areas
([[20261208-0633-threat-scenario-owns-impact-areas]],
[[20261208-0636-pasta-conclusions-own-impact-areas]]). Two details were still
open: conclusions scored before the upgrade, and API clients that send
`impact_areas` for a risk where they are locked.

## Options Considered

- **A: One JSON list column per table (chosen).**
- B: Two link tables like `risk_impact_areas`. Rejected because nothing
  searches on these values in the threat module; reports and filters read the
  risk.

## Decision

- `threat_scenarios` and `pasta_risk_conclusions` each get an `impact_areas`
  JSON column that holds a list of `RiskImpactArea` values.
- A PASTA conclusion without impact areas cannot be published.
- For risks that come from threat modeling, an API update ignores
  `impact_areas` and does not require it. It does not return an error.

## Consequences

### Positive
- ✅ No new tables or models.
- ✅ Older conclusions cannot skip the new requirement.
- ✅ Existing API integrations keep working.

### Negative
- ⚠️ The database does not check the values; the forms do.
- ⚠️ An API client gets no error when its `impact_areas` are ignored. The
  response shows the actual areas.

## Related Decisions

- [[20261208-0638-impact-areas-locked-on-threat-model-risks]]
- [[20261208-0640-impact-areas-required-when-threat-becomes-risk]]
