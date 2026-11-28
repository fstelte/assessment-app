# Release notes 2026.11.8: CSA Design / Existence / Operating Effectiveness

## What's new

- **A second method for control self-assessments.** When you start or assign an assessment, you
  choose one of:
  - **Standard (design / operation / monitoring):** the existing questionnaire, rated green,
    amber or red per question.
  - **Design / Existence / Operating effectiveness:** one conclusion per aspect, **Yes** or
    **No**, with a justification and an optional evidence reference. In Dutch: Opzet / Bestaan /
    Werking.
- **Submit rule for D/E/OE.** *Submit for review* is refused until all three aspects have a Yes or
  No and every No has a justification. The warning names each aspect that needs attention, and
  the answers entered are saved. *Save* is never blocked.
- **Consistency hint.** When a later aspect is Yes while an earlier one is No (Design = No with
  Existence or Operating effectiveness = Yes, or Existence = No with Operating effectiveness =
  Yes), the page shows a hint. It never blocks, and it is visible to reviewers on the read-only
  page.
- **Overview.** The assessments overview has a new **Outcome** column. D/E/OE assessments show
  D / E / OE pills (green ✓ = Yes, red ✗ = No, grey – = not answered). Standard assessments show
  "Standard".
- **Export.** HTML and PDF exports of a D/E/OE assessment list the conclusion, justification,
  evidence, responder and date per aspect. Standard exports are unchanged.

## Who can do what

Nothing changes. Starting, assigning, answering, reviewing, exporting and deleting assessments
use the same roles and checks for both methods. The method is recorded in the audit trail
(`csa_assessment.mode`), and D/E/OE answers are audited through `is_met` and `evidence_uri` on
`csa_assessment_response`.

## Behaviour changes to be aware of

- Every existing assessment becomes the **Standard** method and works exactly as before.
- The method is fixed when the assessment is created. To switch, start or assign a new
  assessment.
- D/E/OE assessments don't fill the per-dimension `design_rating` / `operation_rating` /
  `monitoring_rating` fields.

## Upgrade

- **Database migration `20261128_0001`** runs in the normal release flow (`flask db upgrade`):
  - creates the `csa_assessment_mode` enum and adds `csa_assessments.mode` (NOT NULL, default
    `standard`, so existing rows are filled in automatically);
  - adds `existence` and `operating_effectiveness` to `csa_assessment_dimension`;
  - adds `csa_assessment_responses.is_met` (nullable boolean).

  On PostgreSQL the two enum values are added outside the migration transaction, which
  PostgreSQL requires. Upgrade, downgrade and re-upgrade were tested on PostgreSQL 18 and
  SQLite.
- **Downgrade** removes both columns and the `csa_assessment_mode` type. The two
  `csa_assessment_dimension` values stay on PostgreSQL, which can't remove enum values. D/E/OE
  answers are lost on downgrade.
- **Partial restore from an older backup.** A backup made before this release has no `mode` or
  `is_met` columns. Restoring CSA tables from it gives every restored assessment `mode =
  standard` and leaves `is_met` empty. That is the correct state for assessments that existed
  before this release.
- No new settings, environment variables or deployment changes.

## Known limitations and follow-ups

- The D/E/OE PDF export was checked through its HTML only. Playwright's Chromium was not
  available in the development environment. Open one D/E/OE PDF export after deploying.
- Not included (possible follow-ups): changing the method of an existing assessment, an outcome
  summary on the CSA dashboard or for Standard assessments in the overview, guiding questions
  per D/E/OE aspect, and a default method per control template.
