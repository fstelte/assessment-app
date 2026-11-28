---
type: decision
id: 20261128-1925-csa-deoe-stored-as-responses-with-bool
date: 2026-11-28
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/csa/models/assessment.py
  - scaffold/core/audit.py
  - migrations/versions/
tags: [csa, assessment-mode, schema]
participants: [Ferry Stelte, Claude]
---

# D/E/OE answers are AssessmentResponse rows with a boolean outcome

## Context

The D/E/OE mode needs three yes/no answers per assessment, each with a
justification and optional evidence. `AssessmentResponse` already holds
`dimension`, `answer_text`, `evidence_uri` and `comment`, and `design` is
already a value of `csa_assessment_dimension`.

## Options Considered

- **A: reuse AssessmentResponse and add a nullable boolean `is_met` (chosen).**
- B: reuse `rating`, with yes = green and no = red: rejected. One column would
  then mean two different things, and green/amber/red code would have to
  remember to ignore amber.
- C: six new columns on `Assessment`: rejected. It is a separate code path for
  audit, export and the form.

## Decision

- New `csa_assessment_mode` enum, with values `standard` (current) and `deoe`.
  New column `Assessment.mode` with server default `standard`, so existing rows
  are back-filled.
- `csa_assessment_dimension` gets the values `existence` and
  `operating_effectiveness`. `design` is shared between the modes.
- New column `AssessmentResponse.is_met BOOLEAN NULL`: NULL = not answered yet.
- D/E/OE rows: `question_text` = the aspect key, `answer_text` = justification,
  `evidence_uri` = evidence reference, `rating` stays NULL.
- `Assessment.mode` is added to the audit field list in `scaffold/core/audit.py`.
- One Alembic migration. On Postgres, `ALTER TYPE ... ADD VALUE` runs outside
  the transaction (autocommit block). On SQLite the enum is a plain string or
  CHECK constraint, and the migration handles both.

## Consequences

### Positive
- ✅ The response, audit and export plumbing that already exists also works for D/E/OE.
- ✅ The meaning of `rating` doesn't change.

### Negative
- ⚠️ Postgres enum values can't be removed on downgrade. The downgrade drops
  the columns and the mode type and leaves the two dimension values in place.
- ⚠️ The `(dimension, question_text)` lookup key now has a fixed aspect key in
  D/E/OE mode, so the code must not assume the question set is the only source.

## Related Decisions

- [[20261128-1917-csa-mode-chosen-per-assessment]]
- [[20261128-1918-csa-deoe-one-yes-no-per-aspect]]
