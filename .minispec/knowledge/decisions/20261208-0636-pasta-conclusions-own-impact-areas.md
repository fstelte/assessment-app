---
type: decision
id: 20261208-0636-pasta-conclusions-own-impact-areas
date: 2026-12-08
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/threat/models.py
  - scaffold/apps/threat/forms.py
  - scaffold/apps/threat/routes.py
  - scaffold/apps/threat/services.py
  - migrations/versions/
tags: [risk, threat, pasta, impact-areas]
participants: [Ferry Stelte, Claude]
---

# PASTA risk conclusions also carry impact areas

## Context

Scenarios become the source of impact areas for their linked risk
([[20261208-0633-threat-scenario-owns-impact-areas]]). PASTA risks take another
route: a stage-seven conclusion is published by hand, nothing syncs when the
risk is opened, and the conclusion has no impact areas.

## Options Considered

- A: Scenarios only. Smaller, but PASTA risks would still get their impact
  areas on the risk page instead of in the threat model.
- **B: Include PASTA (chosen).**

## Decision

The PASTA risk conclusion form gets the same five impact areas. Publishing, and
publishing again, makes the risk's areas equal to the conclusion's. The
migration copies the areas of already published risks to their conclusion, as
it does for scenarios
([[20261208-0635-impact-areas-copied-to-scenarios-in-migration]]). The audit
events for scoring and publishing a conclusion both include the areas.

## Consequences

### Positive
- ✅ Every risk that comes from threat modeling gets its areas from there.

### Negative
- ⚠️ Needs a second storage place, form field and data copy.
- ⚠️ A changed conclusion reaches the risk only when it is published again.

## Related Decisions

- [[20261208-0633-threat-scenario-owns-impact-areas]]
- [[20261208-0635-impact-areas-copied-to-scenarios-in-migration]]
