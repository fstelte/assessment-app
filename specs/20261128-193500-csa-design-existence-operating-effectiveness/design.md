---
feature: 20261128-193500-csa-design-existence-operating-effectiveness
status: implemented
created: 2026-11-28
decisions:
  - 20261128-1917-csa-mode-chosen-per-assessment
  - 20261128-1918-csa-deoe-one-yes-no-per-aspect
  - 20261128-1925-csa-deoe-stored-as-responses-with-bool
  - 20261128-1926-csa-deoe-aspects-independent-with-hint
  - 20261128-1930-csa-deoe-submit-validation
  - 20261128-1935-csa-deoe-overview-badge
---

# CSA: Design / Existence / Operating Effectiveness Mode

## Overview

Control Self Assessment gets a **second assessment mode** next to the existing
standard mode (design / operation / monitoring & improvement, with
green/amber/red per question). The new **D/E/OE mode** follows the classic
audit split: **Design**, **Existence (implementation)** and **Operating
Effectiveness**. In a self-assessment, each aspect is marked **yes** or **no**
with a justification and an optional evidence reference.

The mode is chosen once, when an assessment is started or assigned, and can't
be changed afterwards. Existing assessments stay in the standard mode.
Controls, templates and the control importer are unchanged.

## User Stories

- **P1.** As an assessment manager, I want to choose the D/E/OE mode when I
  assign an assessment, so that the assignee concludes on design, existence and
  operating effectiveness.
- **P1.** As a self-assessor, I want to mark Design, Existence and Operating
  Effectiveness as yes or no, each with a justification, so that my conclusion
  is explicit and backed by a reason.
- **P2.** As a self-assessor starting my own assessment, I want to choose the
  mode on the start form.
- **P2.** As a reviewer, I want to see a warning when E or OE is "yes" while an
  earlier aspect is "no", so that I can question combinations that don't make
  sense.
- **P2.** As an assessment manager, I want the overview to show the mode and the
  D/E/OE outcome, so that I can track results without opening every assessment.
- **P2.** As an auditor, I want the HTML/PDF export to show the D/E/OE answers,
  so that the exported evidence means the same as the UI.

### Acceptance Scenarios

1. **Given** the assign form, **when** a manager picks mode "Design / Existence /
   Operating Effectiveness" and submits, **then** the new assessment has
   `mode = deoe`, and its detail page shows three aspect cards instead of the
   question sections.
2. **Given** the start or assign form, **when** no mode is changed, **then** the
   assessment is created with `mode = standard` (current behaviour).
3. **Given** a D/E/OE assessment in progress, **when** the assessor saves with
   only Design answered, **then** the save succeeds and the answers are kept.
4. **Given** a D/E/OE assessment, **when** the assessor submits for review with
   an aspect unanswered, or with a "no" that has no justification, **then** the
   submit is refused with a warning naming the aspect, the status stays
   in-progress, and the entered values are kept.
5. **Given** all three aspects answered and every "no" justified, **when** the
   assessor submits, **then** the status becomes submitted.
6. **Given** Design = no and Existence = yes, **when** the detail page renders
   (editable or read-only), **then** a non-blocking consistency hint is shown.
7. **Given** D/E/OE assessments in the overview, **then** the Outcome column
   shows D / E / OE pills: green (yes), red (no), grey (not answered).
   Standard rows show "Standard".
8. **Given** a D/E/OE assessment, **when** it is exported to HTML or PDF,
   **then** the export lists the three aspects with yes/no, justification,
   evidence, responder and date.
9. **Given** an existing (pre-migration) assessment, **then** it opens, saves and
   exports exactly as before.

## Components

### Mode enum and model (`scaffold/apps/csa/models/assessment.py`)
- `AssessmentMode(enum.Enum)`: `STANDARD = "standard"`, `DEOE = "deoe"`.
- `AssessmentDimension` gets `EXISTENCE = "existence"` and
  `OPERATING_EFFECTIVENESS = "operating_effectiveness"`. `DESIGN` is shared.
- `Assessment.mode` uses `EnumValueType(AssessmentMode, name="csa_assessment_mode")`
  and is NOT NULL, with server default `standard`.
- `AssessmentResponse.is_met = db.Column(db.Boolean, nullable=True)`.
- A module constant `DEOE_ASPECTS = ("design", "existence", "operating_effectiveness")`
  sets the order everywhere.

### Forms (`scaffold/apps/csa/forms/assessment.py`)
- `AssessmentStartForm` and `AssessmentAssignForm` get a
  `mode = RadioField(choices=[("standard", …), ("deoe", …)], default="standard")`.
- `build_deoe_response_form()` returns a form class (subclass of
  `AssessmentResponseForm`, so save and submit stay the same) and a layout list.
  Each aspect has three fields:
  - `{aspect}_is_met`: a `RadioField` with choices `yes` / `no`, Optional;
  - `{aspect}_justification`: a `TextAreaField`;
  - `{aspect}_evidence`: a `StringField`, max 255, Optional.
  - Each layout entry has `aspect`, `label`, `help` (what "yes" means), and the
    field names.

### Routes (`scaffold/apps/csa/routes.py`)
- `start_assessment` / `assign_assessment`: set `assessment.mode` from the form.
- `view_assessment`: branch on `assessment.mode`.
  - Standard: the current code, unchanged.
  - D/E/OE: build the D/E/OE form, preload it from the responses keyed by
    `(aspect, aspect)`, and on POST upsert the three responses (`is_met`,
    `answer_text`, `evidence_uri`, responder, responded_at). No `*_rating`
    roll-up.
  - On submit, `_deoe_submit_errors(responses)` lists the missing answers and
    the "no" answers without a justification. If the list isn't empty, the
    route flashes a warning, does not call `mark_submitted()`, commits the save
    anyway (so the entered values are kept), and redirects.
  - The hint is computed in the route (`_deoe_consistency_hint()`) and passed to
    the template.
  - Review and return stay the same for both modes.
- `overview_assessments`: also `selectinload(Assessment.responses)`. A helper
  builds `{assessment_id: {aspect: True/False/None}}` for D/E/OE rows.
- `export_assessment`: branch on the mode. D/E/OE builds one section with three
  aspect rows.

### Templates
- `start.html`, `assign.html`: a mode radio group with a short description per mode.
- `detail.html`: `{% if assessment.mode.value == 'deoe' %}` shows three aspect
  cards (title, help text, a yes/no segmented radio, justification, evidence)
  and the hint banner. Otherwise the current sections. Tailwind tokens as on
  the existing page. Disabled when `not can_edit`.
- `overview.html`: an "Outcome" column with the D/E/OE pills, or the muted
  "Standard" label.
- `export.html`: a D/E/OE block that uses the same labels as the UI.

### Audit (`scaffold/core/audit.py`)
- Add `mode` to the `Assessment` audit fields. Check that `AssessmentResponse`
  changes (including `is_met`) are audited the same way they are today. If
  responses aren't audited today, leave that as it is (out of scope) and note it.

### Localisation (`scaffold/translations/en.json`, `nl.json`)
New keys under `csa.assessments.mode.*`, `csa.assessments.deoe.*` and
`csa.assessments.overview.table.outcome`, in EN and NL:
- Mode labels: "Standard (design / operation / monitoring)" /
  "Standaard (opzet / werking / monitoring)"; "Design / Existence /
  Operating effectiveness" / "Opzet / Bestaan / Werking".
- Aspect labels and help text: Design (Opzet), "Is the control designed
  adequately to mitigate the risk?"; Existence (Bestaan), "Has the control been
  implemented as designed at a point in time?"; Operating effectiveness
  (Werking), "Has the control operated effectively throughout the period?"
- Yes/No, justification and evidence labels, the hint text, and the submit
  errors (per aspect).

### Migration (`migrations/versions/<date>_csa_assessment_mode.py`)
- Postgres: `CREATE TYPE csa_assessment_mode`. Run
  `ALTER TYPE csa_assessment_dimension ADD VALUE IF NOT EXISTS 'existence'` and
  `... 'operating_effectiveness'` inside `op.get_context().autocommit_block()`.
  Add `csa_assessments.mode` (server default `'standard'`, NOT NULL) and
  `csa_assessment_responses.is_met BOOLEAN NULL`.
- SQLite: `batch_alter_table`. The dimension enum CHECK constraint (if there is
  one) is recreated with the new values.
- Downgrade: drop `is_met`, `mode` and the `csa_assessment_mode` type. The Postgres
  dimension values stay (they can't be removed), as documented in the decision.

## Data Model

```
csa_assessments
  + mode  csa_assessment_mode NOT NULL DEFAULT 'standard'   -- 'standard' | 'deoe'

csa_assessment_responses
  dimension  csa_assessment_dimension  -- + 'existence', 'operating_effectiveness'
  + is_met   BOOLEAN NULL              -- D/E/OE only; NULL = unanswered

D/E/OE response row:  dimension = question_text = <aspect key>
                      is_met, answer_text (justification), evidence_uri
                      rating = NULL
```

## API / Interface

No new endpoints. Changed behaviour:

| Route | Change |
|---|---|
| `GET/POST /csa/assessments/start` | + `mode` field |
| `GET/POST /csa/assessments/assign` | + `mode` field |
| `GET/POST /csa/assessments/<id>` | branches on mode; D/E/OE submit validation |
| `GET /csa/assessments/overview` | + Outcome column |
| `GET /csa/assessments/<id>/export` | branches on mode |

Roles and permissions don't change. Who can start, assign, edit, review or
export is the same as today (constitution II: no access change).

## Constitution Check

- **Module ownership (I):** all code stays in `scaffold/apps/csa/`. The only
  shared surface it touches is the existing audit field registry in
  `scaffold/core/audit.py`. It makes no calls into the `maturity` app.
- **Security and audit (II):** roles and permissions don't change. Who can
  start, assign, edit, review or export is the same as today. `Assessment.mode`
  and `AssessmentResponse.is_met`/`evidence_uri` are added to the audited
  fields. The export is still logged as `csa.assessment.exported`.
- **Tests and migration (III):** pytest coverage for every task is in
  `tests/test_csa_deoe.py`. There is one Alembic migration, `20261128_0001`.
  Upgrade: additive, and existing rows get `standard`. Downgrade: drops the
  columns and the mode type, and the Postgres dimension values stay.
- **UI and translation (IV):** Tailwind and the existing detail-page styling.
  All text goes through `_()`, with EN and NL keys. The export uses the same
  labels as the UI.
- **Operations (V):** the migration runs in the normal release flow, with no
  new environment variables and no deployment changes. A partial restore of
  CSA tables from a backup made before the upgrade fills `mode` from the server
  default (`standard`) and leaves `is_met` NULL. This is mentioned in the
  release notes.

## Testing (pytest)

- Model and migration: the default mode is `standard`, and `is_met` round-trips
  on SQLite. A raw insert without `mode` gets `standard` from the server default
  (the partial-restore case).
- Start/assign: the mode is stored, and the default stays standard.
- Detail D/E/OE: save with partial answers; submit refused when an aspect is
  missing; submit refused when a "no" has no justification; submit accepted;
  the values are kept after a refused submit; read-only after submit.
- Hint: shown for D=no/E=yes, D=no/OE=yes and E=no/OE=yes, and not shown otherwise.
- Overview: pills for D/E/OE, the "Standard" label for standard rows.
- Export: D/E/OE HTML contains the aspect labels and yes/no values.
- Regression: the existing standard tests pass unchanged.

## Delivery

- Bump the `pyproject.toml` version to `2026.11.8`, and record it in
  `docs/history.md` and the release notes.
- `docs/models.md`, CSA section: add `Assessment.mode` and `AssessmentResponse.is_met`.
- User-facing CSA description in `README.md`: describe both modes and the
  D/E/OE submit rule.
- `specs/<feature>/release-notes.md` (linked from the `docs/history.md` row):
  the migration and the partial-restore note.
- `graphify update .` after the code changes.

## Out of Scope

- Changing the mode of an existing assessment.
- A dashboard summary, and a standard outcome summary in the overview.
- Guiding questions per aspect (yes/no per question).
- Enforcing the D → E → OE cascade.
- Template/admin-level mode defaults.

## Open Questions

- Do `AssessmentResponse` changes go through the audit log today? Check in
  `scaffold/core/audit.py` during implementation (see Audit above).
- SQLite CHECK constraint on `csa_assessment_dimension`: confirm whether the
  2024 migration created one (`sa.Enum` with `create_constraint` default) and
  recreate it if needed.
- ~~Version number~~: resolved. The Postgres-password branch was merged as
  2026.11.7, so this feature is **2026.11.8**.
