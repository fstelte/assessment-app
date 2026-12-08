---
type: decision
id: 20261208-0640-impact-areas-required-when-threat-becomes-risk
date: 2026-12-08
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/threat/forms.py
  - scaffold/apps/risk/forms.py
tags: [risk, threat, pasta, impact-areas, validation]
participants: [Ferry Stelte, Claude]
---

# Impact areas are required once a threat becomes a risk

## Context

The risk form requires at least one impact area. On threat-model risks the field
is locked ([[20261208-0638-impact-areas-locked-on-threat-model-risks]]), so that
check must go there, or a risk without areas could never be saved.

## Options Considered

- **A: Required once it becomes a risk (chosen).**
- B: Always optional. Rejected because risks could stay without impact areas.
- C: Always required. Rejected because it forces a choice on scenarios that
  never become a risk.

## Decision

- The scenario form requires at least one area when the treatment is Mitigate,
  because only those scenarios create a risk.
- The PASTA conclusion form always requires at least one area.
- The risk form stops requiring areas for risks that come from threat modeling.
- The sync does not enforce this: existing scenarios without areas keep syncing.

## Consequences

### Positive
- ✅ Keeps the "at least one" rule without slowing down early brainstorming.

### Negative
- ⚠️ Editing an older Mitigate scenario without areas requires choosing one.
- ⚠️ Until then its risk shows no areas, only the note that says where to set them.

## Related Decisions

- [[20261208-0633-threat-scenario-owns-impact-areas]]
- [[20261208-0636-pasta-conclusions-own-impact-areas]]
