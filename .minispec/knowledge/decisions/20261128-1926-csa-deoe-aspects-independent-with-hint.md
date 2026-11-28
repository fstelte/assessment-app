---
type: decision
id: 20261128-1926-csa-deoe-aspects-independent-with-hint
date: 2026-11-28
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/csa/templates/csa/assessments/detail.html
tags: [csa, assessment-mode, ux]
participants: [Ferry Stelte, Claude]
---

# D/E/OE aspects are answered independently, with a non-blocking hint

## Context

In audit practice, a control that is not well designed is usually not tested
for existence or operating effectiveness. The request asks that each aspect can
be marked yes or no.

## Options Considered

- **A: independent, with a hint (chosen).**
- B: enforce the cascade on the server (Design no means E and OE are no):
  rejected. Self-assessors sometimes run a control that works in practice
  before its design is documented, and forcing a "no" would hide that.
- C: fully independent with no hint: rejected. The hint is cheap and helps
  reviewers.

## Decision

- Each aspect can be yes or no on its own.
- When Existence or Operating Effectiveness is "yes" while Design is "no" (or
  OE is "yes" while Existence is "no"), the detail page shows a hint. It is
  visible on the read-only view as well, so reviewers see it. It never blocks
  saving or submitting.

## Consequences

### Positive
- ✅ Matches the request. The self-assessor records what they see.

### Negative
- ⚠️ Combinations that don't make sense are possible. The reviewer, guided by
  the hint, is the control.

## Related Decisions

- [[20261128-1918-csa-deoe-one-yes-no-per-aspect]]
