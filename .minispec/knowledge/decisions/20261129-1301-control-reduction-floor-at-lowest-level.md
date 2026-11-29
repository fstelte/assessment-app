---
type: decision
id: 20261129-1301-control-reduction-floor-at-lowest-level
date: 2026-11-29
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/threat/services.py
  - scaffold/apps/risk/services.py
tags: [threat, risk, residual]
participants: [Ferry Stelte, Claude]
---

# Residual likelihood and impact never go below the lowest level (1)

## Context

The request says that likelihood and impact "can never go under 0". Both
scales run from 1 to 5: on threat scenarios as integers, on risks as
RiskChance (rare…almost_certain) and RiskImpact (insignificant…catastrophic).
Neither scale has a 0.

## Options Considered

- **A: floor at 1 (chosen).** Rare / insignificant is the minimum.
- B: add a 0 level: rejected. It needs an enum migration, plus changes to the
  severity thresholds, the risk level matrix and the score bands, and a
  score of 0 has no meaning in the current model.

## Decision

`residual = max(1, inherent - reduction)`, for likelihood and impact separately.

## Consequences

- ✅ No schema or scale change.
- ⚠️ A score of 1 is the lowest possible, so even fully effective controls
  leave some residual risk. That fits risk practice.
