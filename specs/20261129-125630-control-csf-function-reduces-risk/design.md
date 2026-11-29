---
feature: 20261129-125630-control-csf-function-reduces-risk
status: implemented
created: 2026-11-29
decisions:
  - 20261129-1300-control-reduction-computes-residual
  - 20261129-1301-control-reduction-floor-at-lowest-level
  - 20261129-1305-control-reduction-calculation
  - 20261129-1310-control-residual-computed-when-functional-controls-linked
  - 20261129-1311-control-residual-recalc-on-save-and-review
  - 20261129-1312-control-csf-function-field-and-datasets
---

# Control CSF Function Reduces Threat and Risk Residuals

## Overview

Every CSA control gets one optional **NIST CSF 2.0 function**: Govern,
Identify, Protect, Detect, Respond or Recover. When controls are linked to a
threat scenario or a risk, they lower its **residual** values:

- Govern, Identify, Protect and Detect controls lower the **likelihood**.
- Respond and Recover controls lower the **impact**.

How much a control lowers them depends on its latest **reviewed D/E/OE
self-assessment** (feature 20261128-193500):

- Design only: 0
- Design and Existence: 1
- Design, Existence and Operating Effectiveness: 2

The inherent values stay as entered. The residual never goes below level 1.

Builds on: branch `20261128-193500-csa-design-existence-operating-effectiveness`
(not yet merged into `main`. This branch starts from it).

## User Stories

- **P1.** As a control admin, I want each control to have a CSF function, so
  that the platform knows whether the control lowers likelihood or impact.
- **P1.** As a threat modeller, I want the residual likelihood and impact of a
  scenario to follow from its linked controls and their reviewed D/E/OE
  results, so that the residual risk is backed by evidence instead of a guess.
- **P1.** As a risk manager, I want the same for a standalone risk.
- **P2.** As a reviewer, I want residuals to update when I review a D/E/OE
  assessment, so that the risk picture follows the newest evidence.
- **P2.** As a threat modeller, I want to see which control caused which
  reduction, so that I can explain the residual.
- **P2.** As an admin, I want the bundled ISO and NIST datasets to come with
  functions already filled in.

### Acceptance Scenarios

1. **Given** a control with function Protect and a reviewed D/E/OE assessment
   with D✓ E✓ OE✓, **when** it is linked to a scenario with likelihood 4 and
   impact 4, **then** the residual likelihood is 2 and the residual impact is 4.
2. **Given** a Respond control with D✓ E✓ OE✗, **then** the residual impact is
   the inherent impact minus 1, and the likelihood is unchanged.
3. **Given** a Protect control with D✓ E✓ OE✓ and a scenario with likelihood 2,
   **then** the residual likelihood is 1 (the floor), not 0.
4. **Given** two Protect controls with reductions 1 and 2, **then** the
   likelihood reduction is 2, not 3.
5. **Given** a control whose only D/E/OE assessment is submitted but not
   reviewed, or which has only standard-mode assessments, **then** its
   reduction is 0.
6. **Given** D✗ E✓ OE✓, or D✓ E✗ OE✓, **then** the reduction is 0 (cascade).
7. **Given** a scenario where no linked control has a function, **then** the
   residual fields stay manual, exactly as today.
8. **Given** a scenario where at least one linked control has a function,
   **then** the residual fields are read-only and the form shows the breakdown.
9. **Given** a scenario linked to a risk, **when** the scenario is saved,
   **then** the risk gets the scenario's computed residual through the
   existing sync.
10. **Given** a reviewer moves a D/E/OE assessment to `reviewed`, **then**
    every scenario and standalone risk linking that control is recalculated,
    synced and audited. A risk approval resets if the residual changed.
11. **Given** an admin changes a control's function, **then** the linked
    records are recalculated in the same way.
12. **Given** the built-in ISO or NIST import, **then** every control gets its
    function from the dataset.

## Components

### CSF function enum and column (`scaffold/apps/csa/models/control.py`)
- `CsfFunction(enum.Enum)`: `GOVERN`, `IDENTIFY`, `PROTECT`, `DETECT`,
  `RESPOND`, `RECOVER`, with lowercase values.
- `LIKELIHOOD_FUNCTIONS = {GOVERN, IDENTIFY, PROTECT, DETECT}` and
  `IMPACT_FUNCTIONS = {RESPOND, RECOVER}`.
- `Control.function`: nullable. The column type follows the CSA
  `EnumValueType` convention.

### Reduction service (`scaffold/apps/csa/services/control_effect.py`, new)
- `deoe_level(control) -> int`: 0, 1 or 2, from the newest reviewed D/E/OE
  assessment on the control's templates, using the cascade rule.
- `ControlEffect` (dataclass): `likelihood_reduction`, `impact_reduction`,
  `likelihood_source: Control | None`, `impact_source: Control | None`,
  `applies: bool`. `applies` is true when any linked control has a function.
- `control_effect(controls) -> ControlEffect`: takes the max per axis.
- `apply_reduction(inherent: int, reduction: int) -> int`:
  `max(1, inherent - reduction)`.
- It is pure CSA logic. Threat and risk call it, and it never imports them.

### Threat integration (`scaffold/apps/threat/`)
- `services.apply_control_residual(scenario)`: if `control_effect(...).applies`
  is true, it sets `residual_likelihood` and `residual_impact`, then calls the
  existing `apply_residual_risk_score`.
- The create and edit routes call it after `_attach_controls()` and before
  `sync_scenario_to_risk()`. The existing sync carries the residual to the risk.
- Form and template: when `applies` is true, the residual selects are
  disabled. The server ignores any posted residual values in that case. A
  breakdown panel shows the strongest likelihood control and the strongest
  impact control, each with its function badge, its D/E/OE level and its
  reduction (or "no reviewed D/E/OE assessment").
- Control picker: each option shows a function badge, for example `PR`.
  Controls without a function show none.

### Risk integration (`scaffold/apps/risk/`)
- `services.apply_control_residual(risk)`: only for a **standalone** risk,
  meaning no `ThreatScenario.risk_id` points at it. It sets `residual_chance`
  and `residual_impact` through the 1..5 ↔ enum weights.
- Form, template and picker: the same behaviour as on the threat side.
- Every write path for a standalone risk applies it:
  - the risk form (`risk/routes.py`);
  - the admin risk form (`admin/routes.py`);
  - the REST API (`apply_payload_to_risk`). The API applies it after the
    payload's residual values, so a posted residual can't override a computed
    one.
- `mitigated` keeps its meaning. The residual only counts towards the actual
  score once the risk is mitigated.

### Recalculation trigger
- `recalculate_residuals_for_controls(control_ids, *, trigger)`: finds the
  open scenarios and standalone risks that link any of the controls, runs the
  apply functions, syncs the scenarios, and writes one audit event per changed
  record with `trigger` (`{"assessment_id": …}` or `{"control_id": …}`).
- Called from: the CSA review route (`csa/routes.py`, around `mark_reviewed()`,
  D/E/OE mode only), and admin `edit_control` plus the importer when
  `function` changes.

### Datasets and importer
- `iso_27002_controls.json`: a `"function": "Protect"` (etc.) key on each of
  the 28 controls.
- `nist_sp_800-53r5_controls.json` (text format): a `function <Name>` line per
  control. `_parse_nist_lines` reads it.
- Proposed NIST defaults per family, with exceptions per control in the diff:
  - Govern: PM, PL, PS, PT, SR, and the `-1` "Policy and Procedures" controls
  - Identify: RA, CA, CM-8
  - Protect: AC, AT, CM, IA, MA, MP, PE, SA, SC, SI
  - Detect: AU, SI-4, CA-7
  - Respond: IR
  - Recover: CP
- `_normalise_control_metadata` / `ControlMetadata` get `function`. A value is
  parsed without regard to case, and an unknown value is an import error for
  that entry. `upsert_control` overwrites the function when it is provided and
  keeps the stored one when it is absent.

### Admin UI (`scaffold/apps/admin/`)
- `ControlCreateForm` / `ControlUpdateForm`: a `function` `SelectField` with a
  blank "not classified" choice.
- `controls.html`: a function column with a badge. `control_edit.html`: the
  select.

### Audit (`scaffold/core/audit.py`)
- Add `function` to the audited `Control` fields. The risk residual changes are
  already audited through `risk_synced_from_threat` and the `Risk` model config.
  The new recalculation event is `residual_recalculated_from_controls`.

### Localisation (`scaffold/translations/en.json`, `nl.json`)
- `csa.controls.function.{govern,identify,protect,detect,respond,recover,none}`,
  plus short badges (GV, ID, PR, DE, RS, RC).
- The breakdown labels and the "computed from controls" help text in EN and NL.
  NL function names: Besturen, Identificeren, Beschermen, Detecteren,
  Reageren, Herstellen.

### Migration (`migrations/versions/20261129_0001_csa_control_function.py`)
- Postgres: `CREATE TYPE csa_control_function` and add `csa_controls.function`
  as NULL.
- SQLite: `batch_alter_table`.
- No backfill. Admins re-run the built-in import (release notes).
- Downgrade: drop the column and the type.

## Data Model

```
csa_controls
  + function  csa_control_function NULL  -- govern|identify|protect|detect|respond|recover

(no change to threat_scenarios / risk_items: residual_* columns are reused)

reduction(control) = cascade(latest reviewed D/E/OE assessment)   ∈ {0,1,2}
likelihood_red     = max(reduction(c) for c in linked if c.function ∈ {GV,ID,PR,DE})  default 0
impact_red         = max(reduction(c) for c in linked if c.function ∈ {RS,RC})        default 0
residual_x         = max(1, inherent_x − x_red)
```

## API / Interface

No new endpoints. Changed behaviour:

| Route | Change |
|---|---|
| Threat scenario create/edit | computed residual + breakdown + picker badges |
| Risk create/edit (standalone) | computed residual + breakdown + picker badges |
| CSA assessment review | triggers recalculation for D/E/OE assessments |
| Admin control create/edit | + `function` field; edit triggers recalculation |
| Admin control import (file / builtin) | reads `function`; recalculates changed controls |

Roles and permissions don't change.

## Constitution Check

- **Module ownership (I):** the reduction logic lives in `csa/services`.
  Threat and risk consume it, which is a documented cross-module call. The
  CSA review route calling the recalculation is the one reverse dependency
  (see Open Questions).
- **Security and audit (II):** no change to who can do what. `Control.function`
  is audited, and each recalculation is audited with its trigger. A CSA
  review can reset risk owner approvals, which is intended and visible in the
  audit log.
- **Tests and migration (III):** one migration. Pytest in
  `tests/test_control_function_residual.py`.
- **UI and translation (IV):** Tailwind badges and the existing form styling.
  EN and NL keys.
- **Operations (V):** no new environment variables. Release notes ask admins to
  re-run the built-in import.

## Testing (pytest)

- `deoe_level`: the cascade table, reviewed only, newest wins, standard mode
  gives 0.
- `control_effect`: max per axis, function routing, `applies` false when no
  control has a function.
- The floor at 1 for both axes.
- Threat create/edit: computed residual, posted residual ignored when computed,
  manual residual when `applies` is false, and the sync to the risk.
- Standalone risk: computed residual. A synced risk is not recalculated from
  its own controls.
- Review trigger: residual updated, audited, approval reset.
- Function edit trigger.
- Importer: ISO JSON `function`, NIST `function` line, unknown value is an
  error, absent key keeps the stored value.
- The admin form round-trip.
- Regression: the existing threat/risk/CSA tests pass.

## Delivery

- Bump the version to **2026.11.9** and record it in `docs/history.md` and the
  release notes (`specs/<feature>/release-notes.md`).
- `docs/models.md`: `Control.function`. README: describe the CSF function and
  the residual rule.
- `graphify update .` after the code changes.

## Out of Scope

- Several functions per control.
- Summing reductions across controls (defence in depth).
- Reductions from standard-mode assessments.
- A 0 level on the likelihood or impact scale.
- A manual override of a computed residual.
- Backfilling functions in the migration.

## Open Questions

- **Reverse dependency:** where should `recalculate_residuals_for_controls`
  live? Lean: `scaffold/apps/risk/services.py`, which imports threat lazily as
  the sync already does. CSA calls it through a lazy import inside the review
  route. The alternative is a small signal in `csa` that threat and risk
  subscribe to. Decide in `/minispec.tasks`.
- **Standalone risk check:** "no `ThreatScenario.risk_id` points to it" needs a
  query per risk. Confirm that it performs well enough on the risk list (it is
  only needed on the form and in the recalculation).
- **Closed and archived records:** the recalculation skips closed risks and
  archived scenarios. Confirm.
- **NIST function mapping:** the engineer reviews the per-control exceptions in
  the dataset diff.
