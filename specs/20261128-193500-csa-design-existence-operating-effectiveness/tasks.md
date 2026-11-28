---
feature: 20261128-193500-csa-design-existence-operating-effectiveness
status: implemented
created: 2026-11-28
chunk_size: adaptive
total_tasks: 7
estimated_lines: 550
---

# CSA: Design / Existence / Operating Effectiveness Mode — Tasks

## Overview

These tasks implement the second CSA assessment mode (D/E/OE, yes/no per
aspect) as set out in [design.md](design.md). Tests are written in the same
task as the code they cover. New tests go in `tests/test_csa_deoe.py` and
reuse the helpers and fixtures in `tests/test_csa_authorization.py` and
`tests/conftest.py`.

Open questions from the design, resolved while planning:
- **Audit:** `AssessmentResponse` changes are already audited
  (`scaffold/core/audit.py:495`). `is_met` and `evidence_uri` are added to that
  field list, and `mode` to the `Assessment` field list.
- **SQLite CHECK constraint:** `20241024_0003` used `sa.Enum` without
  `create_constraint`, so there is no constraint to recreate. Only Postgres
  needs `ALTER TYPE`.
- **Migration parent:** `down_revision = "20261119_0001"` (the current head on `main`).

## Task List

### Foundation

#### Task 1: Model, migration and audit fields
- **Estimate:** ~90 lines
- **Files:** `scaffold/apps/csa/models/assessment.py`, `scaffold/apps/csa/models/__init__.py`,
  `migrations/versions/20261128_0001_csa_assessment_mode.py` (new),
  `scaffold/core/audit.py`, `tests/test_csa_deoe.py` (new)
- **Description:**
  - Add `AssessmentMode` (`standard`, `deoe`) and `DEOE_ASPECTS = ("design", "existence", "operating_effectiveness")`.
  - Add `AssessmentDimension.EXISTENCE` and `OPERATING_EFFECTIVENESS`.
  - Add `Assessment.mode`, using `EnumValueType(AssessmentMode, name="csa_assessment_mode")`,
    NOT NULL, default and server default `standard`.
  - Add `AssessmentResponse.is_met`, Boolean, nullable.
  - Migration:
    - On Postgres, create the `csa_assessment_mode` type, then run
      `ALTER TYPE csa_assessment_dimension ADD VALUE IF NOT EXISTS ...` (×2)
      inside `op.get_context().autocommit_block()`.
    - Add both columns. Use `batch_alter_table` so it works on SQLite.
    - Downgrade drops the columns and the mode type. The dimension values stay.
  - Audit: add `mode` to the Assessment fields, and `is_met` and
    `evidence_uri` to the AssessmentResponse fields.
- **Depends on:** None
- **Acceptance:** A new assessment defaults to `standard`. A raw SQL insert
  without `mode` gets `standard` from the server default (the partial-restore
  case). `is_met`
  True/False/None saves and loads correctly. An existing database upgrades
  without errors.
- **Evidence:** New model tests pass. `flask db upgrade` runs on SQLite, and on
  Postgres if it's available. The existing `tests/test_csa_authorization.py`
  passes.

#### Task 2: Mode selector on start and assign
- **Estimate:** ~70 lines
- **Files:** `scaffold/apps/csa/forms/assessment.py`, `scaffold/apps/csa/routes.py`,
  `scaffold/apps/csa/templates/csa/assessments/start.html`, `.../assign.html`,
  `scaffold/translations/en.json`, `scaffold/translations/nl.json`, `tests/test_csa_deoe.py`
- **Description:** Add a `mode` RadioField (default `standard`) to
  `AssessmentStartForm` and `AssessmentAssignForm`.
  - `start_assessment` and `assign_assessment` set `assessment.mode` from the form.
  - Both pages get a radio group with a short description of each mode, using
    Tailwind and the existing field styling.
  - Add EN and NL text for the `csa.assessments.mode.*` keys.
- **Depends on:** Task 1
- **Acceptance:** Choosing D/E/OE on either form creates an assessment with
  `mode = deoe`. Without a choice, the mode is `standard`.
- **Evidence:** Tests for start and assign with and without the mode pass. The
  existing authorization tests pass.

### Core Implementation

#### Task 3: D/E/OE answer form, saving and detail cards
- **Estimate:** ~150 lines
- **Files:** `scaffold/apps/csa/forms/assessment.py`, `scaffold/apps/csa/forms/__init__.py`,
  `scaffold/apps/csa/routes.py`, `scaffold/apps/csa/templates/csa/assessments/detail.html`,
  `scaffold/translations/en.json`, `scaffold/translations/nl.json`, `tests/test_csa_deoe.py`
- **Description:**
  - `build_deoe_response_form()` returns a form class (a subclass of
    `AssessmentResponseForm`) and a layout list. Each aspect has an
    `{aspect}_is_met` RadioField (yes/no, Optional), an
    `{aspect}_justification` TextAreaField and an `{aspect}_evidence`
    StringField (max 255).
  - `view_assessment` branches on `assessment.mode`:
    - D/E/OE preloads the form from the responses keyed by `(aspect, aspect)`.
    - On save, D/E/OE upserts the three responses (`is_met`, `answer_text`,
      `evidence_uri`, `responder`, `responded_at`), with no `*_rating`
      roll-up.
    - After submit, the D/E/OE fields are disabled.
    - The standard code path is left unchanged.
  - `detail.html` shows three aspect cards (title, help text, yes/no segmented
    radio, justification, evidence) when the mode is `deoe`.
  - Add EN and NL text for `csa.assessments.deoe.*`: the aspect labels and help
    text, yes/no, and the justification and evidence labels.
- **Depends on:** Tasks 1, 2
- **Acceptance:** A D/E/OE assessment shows three cards. A partial save keeps
  the values, and the page shows them again after reload. The page is
  read-only after submit. Standard assessments look and behave exactly as
  before.
- **Evidence:** Tests for the D/E/OE GET, partial-save POST and read-only state
  pass. The existing CSA tests pass.

#### Task 4: Submit check and consistency hint
- **Estimate:** ~80 lines
- **Files:** `scaffold/apps/csa/routes.py`, `scaffold/apps/csa/templates/csa/assessments/detail.html`,
  `scaffold/translations/en.json`, `scaffold/translations/nl.json`, `tests/test_csa_deoe.py`
- **Description:**
  - `_deoe_submit_errors(responses)` lists the unanswered aspects and the "no"
    aspects that have no justification.
  - On a D/E/OE submit with errors, the route commits the save, flashes a
    warning naming the aspects, does not call `mark_submitted()`, and
    redirects.
  - `_deoe_consistency_hint(responses)` returns a hint when E or OE is "yes"
    while D is "no", or when OE is "yes" while E is "no".
  - The hint banner is shown on the editable and the read-only view.
  - Add EN and NL text for the submit errors and the hint.
- **Depends on:** Task 3
- **Acceptance:**
  - A submit with an unanswered aspect is refused, and so is one with an
    unjustified "no". The status stays in-progress and the values are kept.
  - A complete submit sets the status to submitted.
  - The hint appears for the three inconsistent combinations, and only for
    those.
- **Evidence:** Parametrised tests for every refusal case, the success case
  and each hint combination pass.

### Integration & Polish

#### Task 5: Overview Outcome column [P]
- **Estimate:** ~60 lines
- **Parallel:** Can run alongside Task 6
- **Files:** `scaffold/apps/csa/routes.py`, `scaffold/apps/csa/templates/csa/assessments/overview.html`,
  `scaffold/translations/en.json`, `scaffold/translations/nl.json`, `tests/test_csa_deoe.py`
- **Description:**
  - `overview_assessments` adds `selectinload(Assessment.responses)` and builds
    `{assessment_id: {aspect: True/False/None}}` for D/E/OE rows.
  - The overview gets an "Outcome" column. For D/E/OE rows it shows D / E / OE
    pills (green = yes, red = no, grey = not answered), each with a localised
    `title` and `aria-label`. Standard rows show a muted "Standard" label.
  - Add the `csa.assessments.overview.table.outcome` key and the pill text in
    EN and NL.
- **Depends on:** Task 3 (aspect labels and translation keys). Tests seed the
  responses directly
- **Acceptance:** The overview shows the correct pills for a D/E/OE assessment
  with mixed answers, and "Standard" for a standard assessment.
- **Evidence:** An overview test checks the rendered aria-labels and the
  Standard label, and passes.

#### Task 6: Export branch [P]
- **Estimate:** ~60 lines
- **Parallel:** Can run alongside Task 5
- **Files:** `scaffold/apps/csa/routes.py`, `scaffold/apps/csa/templates/csa/assessments/export.html`,
  `tests/test_csa_deoe.py`
- **Description:**
  - `export_assessment` branches on the mode. For D/E/OE it builds one section
    of three aspect rows: label, yes/no/not answered, justification, evidence,
    responder and date.
  - `export.html` renders this block with the same labels as the UI.
  - The standard export is unchanged.
- **Depends on:** Task 3 (aspect labels and translation keys)
- **Acceptance:** The HTML export of a D/E/OE assessment contains all three
  aspects with their values. The PDF uses the same HTML.
- **Evidence:** An export test on `?format=html` checks the aspect labels and
  the yes/no values, and passes. The existing export behaviour is unchanged.

#### Task 7: Docs, version and release
- **Estimate:** ~40 lines
- **Files:** `docs/models.md` (CSA section), `README.md` (CSA description),
  `pyproject.toml`, `docs/history.md` (one table row in the existing format),
  `specs/20261128-193500-csa-design-existence-operating-effectiveness/release-notes.md` (new),
  and `graphify-out/` (via `graphify update .`)
- **Description:**
  - Document both modes, the D/E/OE submit rule and the consistency hint.
  - Raise the version from `2026.11.7` to **`2026.11.8`** (the Postgres-password
    branch was merged first, as PR #127) and name it in the history entry and
    the release notes.
  - In the release notes, mention migration `20261128_0001`, and that a partial
    restore of CSA tables from a pre-upgrade backup fills `mode = standard`
    and leaves `is_met` empty.
  - Run `graphify update .`.
- **Depends on:** Tasks 1–6
- **Acceptance:** The docs describe the feature. The version follows the
  constitution's YEAR.MONTH.N rule.
- **Evidence:** The full `pytest` suite passes, and `graphify update .`
  completes.

## Notes
- Translations are added in the task that introduces the UI that uses them, as
  constitution IV requires. EN and NL are kept in sync, and nothing is
  hard-coded.
- No roles or permissions change. The existing `_user_can_access` and
  `_has_assessment_management_role` checks cover both modes.
- `rating` stays NULL on D/E/OE rows. Code that reads `rating` must not assume
  every response has a standard rating.
- Deferred (see the design's Out of Scope section): changing the mode of an
  existing assessment, a dashboard summary, a standard outcome summary,
  guiding questions per aspect, an enforced cascade, and template-level
  defaults.

## Progress
- [x] Task 1: Model, migration and audit fields
- [x] Task 2: Mode selector on start and assign
- [x] Task 3: D/E/OE answer form, saving and detail cards
- [x] Task 4: Submit check and consistency hint
- [x] Task 5: Overview Outcome column
- [x] Task 6: Export branch
- [x] Task 7: Docs, version and release
