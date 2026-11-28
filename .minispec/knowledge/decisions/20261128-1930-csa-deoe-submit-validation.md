---
type: decision
id: 20261128-1930-csa-deoe-submit-validation
date: 2026-11-28
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/csa/routes.py
tags: [csa, assessment-mode, validation]
participants: [Ferry Stelte, Claude]
---

# D/E/OE submit requires every aspect answered and a justification for each "no"

## Context

The standard mode lets an assessment be submitted with blank answers. A yes/no
assessment with an unanswered aspect gives no conclusion, and a "no" without a
reason gives the control owner nothing to act on.

## Options Considered

- **A: all three answered, and a justification for every "no" (chosen).**
- B: all three answered, and a justification for every aspect: rejected for
  now. It adds friction for "yes" answers. It can be tightened later.
- C: nothing required: rejected. It gives incomplete conclusions.

## Decision

- **Save** always works, and partial answers are allowed.
- **Submit for review** in D/E/OE mode is refused (flash warning, nothing is
  submitted, entered values are kept) when an aspect has no yes/no, or when an
  aspect is "no" and its justification is empty.
- Validation runs on the server. The standard mode is unchanged.

## Consequences

### Positive
- ✅ Every submitted D/E/OE assessment has a full conclusion, and every gap has a reason.

### Negative
- ⚠️ The two modes behave differently at submit. This is intentional and is
  documented in the user docs.

## Related Decisions

- [[20261128-1918-csa-deoe-one-yes-no-per-aspect]]
