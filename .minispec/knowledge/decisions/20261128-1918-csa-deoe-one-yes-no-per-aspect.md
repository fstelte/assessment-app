---
type: decision
id: 20261128-1918-csa-deoe-one-yes-no-per-aspect
date: 2026-11-28
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/csa/forms/assessment.py
  - scaffold/apps/csa/templates/csa/assessments/detail.html
tags: [csa, assessment-mode]
participants: [Ferry Stelte, Claude]
---

# The D/E/OE mode asks one yes/no per aspect

## Context

In the D/E/OE mode, a self-assessor has to be able to mark Design, Existence
and Operating Effectiveness as yes or no.

## Options Considered

- **A: one yes/no per aspect, with a justification and optional evidence (chosen).**
- B: several guiding questions per aspect, each yes/no, rolled up into the
  aspect: rejected for now. It needs a new question set and roll-up rules
  without a clear need.
- C: keep the existing questions and add a D/E/OE conclusion on top: rejected.
  It mixes two methods in one form.

## Decision

- A D/E/OE assessment has exactly three answers: Design, Existence,
  Operating Effectiveness. Each one is yes or no, with a justification text and
  an optional evidence reference.

## Consequences

### Positive
- ✅ Simple and recognisable for auditors (the classic ToD/ToE/ToOE split).

### Negative
- ⚠️ Less guidance for the self-assessor than the question-based mode. The
  aspect help text has to explain what "yes" means.

## Related Decisions

- [[20261128-1917-csa-mode-chosen-per-assessment]]
