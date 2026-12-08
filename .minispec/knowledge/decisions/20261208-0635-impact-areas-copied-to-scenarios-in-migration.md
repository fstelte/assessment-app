---
type: decision
id: 20261208-0635-impact-areas-copied-to-scenarios-in-migration
date: 2026-12-08
status: accepted
supersedes: null
superseded_by: null
impacts:
  - migrations/versions/
  - scaffold/apps/threat/services.py
tags: [risk, threat, sync, impact-areas, migration]
participants: [Ferry Stelte, Claude]
---

# The migration copies existing impact areas from linked risks to scenarios

## Context

Scenarios become the source of impact areas
([[20261208-0633-threat-scenario-owns-impact-areas]]). The risk edit page re-syncs on every visit, so a
scenario that starts empty would erase areas picked by hand on its risk.

## Options Considered

- **A: Copy each linked risk's areas to its scenario in the migration (chosen).**
- B: Skip the sync when the scenario has no areas. Rejected because risk and
  scenario could differ, and clearing a scenario would never clear its risk.
- C: Start empty. Rejected because it loses assessment data.

## Decision

The migration that adds scenario impact areas also copies the areas of every
linked risk to its scenario. After that the sync always makes the risk's areas
equal to the scenario's, including when the scenario has none.

## Consequences

### Positive
- ✅ No data is lost, and risk and scenario match right after the upgrade.
- ✅ The sync rule has no exceptions.

### Negative
- ⚠️ The migration moves data, so it needs its own test.

## Related Decisions

- [[20261208-0633-threat-scenario-owns-impact-areas]]
