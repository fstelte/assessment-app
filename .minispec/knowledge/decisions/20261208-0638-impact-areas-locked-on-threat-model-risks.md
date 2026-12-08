---
type: decision
id: 20261208-0638-impact-areas-locked-on-threat-model-risks
date: 2026-12-08
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/risk/forms.py
  - scaffold/apps/risk/routes.py
  - scaffold/apps/risk/services.py
  - scaffold/apps/risk/templates/risk/form.html
  - scaffold/apps/admin/routes.py
tags: [risk, threat, pasta, impact-areas, ui, api]
participants: [Ferry Stelte, Claude]
---

# Impact areas are locked on every risk that comes from threat modeling

## Context

Scenario-linked risks already have read-only, sync-managed fields. PASTA risks
have none, and refresh only when the conclusion is published again
([[20261208-0636-pasta-conclusions-own-impact-areas]]). The admin risk form and
the risk API can change impact areas too.

## Options Considered

- **A: Lock only the impact areas on PASTA risks (chosen).**
- B: Keep them editable. Rejected because the risk could differ from the threat
  model, and the next publish would silently overwrite what was entered.

## Decision

On `/risk/<id>/edit`, impact areas are read-only for scenario-linked and PASTA
risks. A note links to the scenario detail page or the PASTA model detail page,
which every logged-in user can open ([[20261119-0800-asset-picker-checklist-gap-resolutions]]).
The other fields of a PASTA risk stay editable. Admin form submissions and the
risk API leave the impact areas of these risks unchanged.

The admin risk pages already give a server error when opened. Repairing them is a
separate follow-up (decided in /minispec.analyze).

## Consequences

### Positive
- ✅ A risk's areas always equal what the threat model last synced or published.

### Negative
- ⚠️ Changing a PASTA risk's areas takes two steps: edit the conclusion, then
  publish again.
- ⚠️ Only admins and assessment managers can set these areas, through the threat
  model. Before, any logged-in user could set them on the risk.
- ⚠️ A PASTA risk has one locked field among editable ones, so it needs a note.

## Related Decisions

- [[20261208-0633-threat-scenario-owns-impact-areas]]
- [[20261208-0636-pasta-conclusions-own-impact-areas]]
