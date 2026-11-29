# Release notes 2026.11.9: Control CSF function lowers threat and risk residuals

## What's new

- **A CSF function per control.** Every CSA control can have one NIST CSF 2.0 function: Govern,
  Identify, Protect, Detect, Respond or Recover (NL: Besturen, Identificeren, Beschermen,
  Detecteren, Reageren, Herstellen). Admins set it on the control edit page in
  `/admin/controls`, and the control list shows it as a badge (GV, ID, PR, DE, RS, RC).
- **Importer.** JSON imports read a `"function"` key per control (any capitalisation). The NIST
  text format reads a `function <Name>` line. An unknown value is reported as an error for that
  entry, and the other entries are still imported. A control without the key keeps its stored
  function.
- **Bundled datasets.** The ISO 27002 (28) and NIST 800-53 (324) datasets now include a function
  for every control.
- **Residual from controls.** When a threat scenario or a standalone risk links a control with a
  function, the residual likelihood and impact are computed:
  - Govern, Identify, Protect and Detect controls lower the **likelihood**. Respond and Recover
    controls lower the **impact**.
  - The reduction comes from the control's latest **reviewed** Design / Existence / Operating
    effectiveness assessment:
    - design only: 0
    - design and existence: 1
    - design, existence and operating effectiveness: 2

    Counting stops at the first No. Standard-method and unreviewed assessments give 0.
  - Per axis the strongest linked control counts (at most 2). The residual never drops below 1
    (rare / insignificant).
  - The residual fields are then read-only, and a panel on the form shows the control behind
    each reduction. The scenario detail page shows the same panel. The control pickers show each
    control's function badge.
  - Without a linked control that has a function, the residual stays manual, as before.
- **Recalculation.** Residuals follow the evidence. They are recalculated when the scenario or
  risk is saved, when a D/E/OE assessment of a linked control is **approved**, and when a
  control's function changes (admin edit or import). Archived scenarios and closed risks are
  skipped.

## Who can do what

Nothing changes in roles or permissions. Who can edit controls, scenarios and risks, and who can
review assessments, is the same as before. `Control.function` is audited on `csa_control`, and
every recalculation writes a `residual_recalculated_from_controls` event per changed scenario or
risk. The event records the trigger (`assessment_id`, `control_id` or `control_import`) and the
values before and after.

## Behaviour changes to be aware of

- **Approving a D/E/OE assessment can change residuals and reset risk approvals.** The residual
  is a material field, so when a review changes it, an approved risk goes back to **Awaiting
  approval**. The audit log shows the assessment that caused it.
- **The API can no longer override a computed residual.** A `residual_chance` /
  `residual_impact` in a POST or PUT to `/api/risks` is replaced by the computed value when the
  risk links a control with a function.
- **Threat-linked risks** keep getting their residual from the scenario. Their own controls are
  not used for the calculation.
- If the last control with a function is removed, the form becomes manual again and starts from
  the last computed values.

## Upgrade

- **Database migration `20261129_0001`** runs in the normal release flow (`flask db upgrade`).
  It creates the `csa_control_function` enum (PostgreSQL) and adds `csa_controls.function`
  (nullable). Existing controls start without a function, so nothing changes for existing
  scenarios and risks until functions are set.
  Upgrade, downgrade and re-upgrade were tested on PostgreSQL 18 and SQLite.
- **Fill the functions after upgrading.** In `/admin/controls`, run the built-in **ISO** and/or
  **NIST** import again. It updates the existing controls and sets their function. Linked
  scenarios and risks are recalculated as part of the import, which can reset risk approvals
  (see above). Controls you created yourself need a function set by hand.
- **Re-importing overwrites a function an admin changed by hand** for controls in the dataset.
- **Downgrade** drops the column and the enum type. The computed residual values stay on the
  scenarios and risks as ordinary manual values.
- **Partial restore from an older backup.** Controls restored from a backup made before this
  release have no function, so they don't lower any residual until it is set again.
- No new settings, environment variables or deployment changes.

## Known limitations and follow-ups

- The breakdown panel reflects the saved (or last posted) control selection. It doesn't update
  live while you tick controls on the form.
- Existing bugs noticed during this work, not fixed here:
  - the admin "new control" button uses GET on a POST-only route;
  - the admin risk edit page fails to load (`form.category` in `admin/_risk_form.html`);
  - the admin control list filters reference `Control.identifier` / `Control.title`, which
    don't exist.
- Not included (possible follow-ups): several functions per control, adding up reductions
  across controls, a manual override of a computed residual, and recalculating when a reviewed
  assessment is deleted.
