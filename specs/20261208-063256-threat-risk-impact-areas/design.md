---
feature: 20261208-063256-threat-risk-impact-areas
status: planned
created: 2026-12-08
decisions:
  - 20261208-0633-threat-scenario-owns-impact-areas
  - 20261208-0635-impact-areas-copied-to-scenarios-in-migration
  - 20261208-0636-pasta-conclusions-own-impact-areas
  - 20261208-0638-impact-areas-locked-on-threat-model-risks
  - 20261208-0640-impact-areas-required-when-threat-becomes-risk
  - 20261208-0641-threat-impact-areas-json-columns-and-gates
---

# Impact Areas From the Threat Model

## Overview

A risk that comes from threat modeling gets its impact areas from the threat
model. Today the threat model has no impact areas, so someone picks them by hand
on `/risk/<id>/edit`. This feature adds the risk module's five areas to threat
scenarios and PASTA risk conclusions, copies them to the risk, and makes them
read-only there.

"Threat-model risk" below means a risk linked to a threat scenario
(`ThreatScenario.risk_id`) or published from a PASTA conclusion
(`PastaRiskConclusion.published_risk_id`).

## User Stories

- As a threat modeler, I want to record which parts of the business a threat
  affects, so that nobody has to add this later on the risk.
- As a risk manager, I want a risk to show the same impact areas as its threat
  model, so that I can trust both.

### Acceptance Scenarios

1. **Given** a Mitigate scenario with Financial and Privacy, **when** it is
   saved, **then** its risk has exactly those two areas.
2. **Given** a scenario with treatment Mitigate and no areas, **when** the form is
   submitted, **then** it shows an error on the field and saves nothing.
3. **Given** a scenario with another treatment or none, **then** it can be saved
   without areas.
4. **Given** a scenario-linked risk, **when** its edit page is opened, **then** the
   areas are read-only and a note links to the scenario.
5. **Given** a PASTA risk, **when** its edit page is opened, **then** only the areas
   are read-only and a note links to the PASTA model's detail page. Other fields
   can be saved.
6. **Given** a PASTA conclusion with changed areas, **when** it is published again,
   **then** the risk has the new areas. Until then it keeps the old ones.
7. **Given** a PASTA conclusion without areas, **when** someone publishes it,
   **then** publishing is blocked and the reason is shown.
8. **Given** a threat-model risk, **when** an admin form submission or the API sends
   other areas, **then** the update succeeds and the areas stay the same.
9. **Given** a linked risk with areas before the upgrade, **when** the migration has
   run, **then** its scenario or conclusion has the same areas, and opening the
   risk does not change them.
10. **Given** a manual risk, **then** its impact areas stay editable and required.

## Components

### Threat module (`scaffold/apps/threat/`)

- **Scenario form:** multi-select `impact_areas` next to C/I/A, with the choices
  from `impact_area_choices()` in the risk module. Required when the treatment is
  Mitigate. The edit form is pre-filled, and the detail page shows the areas.
- **PASTA conclusion form:** the same field, always required. The
  `pasta_risk_conclusion_scored` audit event includes the areas.
- **`PastaRiskConclusion`:** missing areas make `is_publishable` false and add an
  entry to `blocked_reasons`.
- **`sync_scenario_to_risk`:** calls `set_impact_areas` when it creates or updates
  a risk. An empty list clears the risk's areas. The areas are added to
  `_risk_sync_snapshot`, so the audit event lists changes.
- **`publish_pasta_conclusion_to_risk`:** calls `set_impact_areas` on every publish.
  The `pasta_risk_conclusion_published` audit event includes the areas.

### Risk module (`scaffold/apps/risk/`)

- **Ownership check:** one helper decides whether a risk is a threat-model risk.
  The edit page, admin form and API all use it. `is_threat_linked` keeps its
  current meaning (scenarios only), because it also controls the residual.
- **`RiskForm`:** `impact_areas` joins `SYNC_MANAGED_FIELDS` for scenario-linked
  risks. For PASTA risks, only this field is disabled and no longer required.
- **Edit page:** does not write areas for threat-model risks. A disabled field is
  not posted, so the page fills it from the risk, also when a failed save shows
  the form again. The note also appears when there are no areas, so users know
  where to set them. It links to the scenario detail page or the PASTA model detail
  page, because every logged-in user can open those (as in decision
  `20261119-0800`). The conclusion form is only for admins and assessment managers.
- **API:** `apply_payload_to_risk` ignores `impact_areas` for threat-model risks and
  does not require it. Creating a risk works as before.

### Admin module (`scaffold/apps/admin/`)

- Submitting the risk edit form does not change or require the areas of
  threat-model risks. Its other fields work as before.
- The template does not change. `/admin/risks/create` and `/admin/risks/<id>` already
  give a server error when opened, because `_risk_form.html` uses fields that
  `RiskForm` no longer has. Repairing them is a separate follow-up.

## Data Model

| Table | Column | Type |
|---|---|---|
| `threat_scenarios` | `impact_areas` | JSON, list of `RiskImpactArea` values |
| `pasta_risk_conclusions` | `impact_areas` | JSON, list of `RiskImpactArea` values |

The list is sorted and has no duplicates. A missing value counts as an empty list.

One Alembic migration after `20261129_0001` adds both columns and copies the rows
in `risk_impact_areas` to the linked scenario or conclusion. The risk's own rows
are not changed. The downgrade drops both columns; the risks keep their areas.

## API/Interface

There are no new routes. `PUT` on a risk changes only as described above, and the
response shows the actual areas.

## Edge Cases

- **Scenario that closes its risk:** the sync returns before copying, as it does for
  the other fields. The closed risk keeps its last areas until it is reopened.
- **Deleted scenario or conclusion:** the link is gone, so the risk becomes a manual
  risk with editable, required areas.
- **Approval:** impact areas are not among the fields that reset an owner's approval.
  That stays the same.
- **Scenario generated from a PASTA finding:** starts without areas and without a
  treatment, so it creates no risk until someone completes the form.

## Constitution Check

- **Module ownership:** the threat module owns the values; the risk module owns the
  list of areas and the lock.
- **Security and audit:** the roles themselves do not change, but who can set these
  areas does. Today any logged-in user can set them on the risk. Afterwards only
  admins and assessment managers can, through the threat model. Changes to
  scenarios, conclusions and synced risks are in the audit log.
- **Localization:** new texts in `en.json` and `nl.json`.
- **Tests:** scenario sync and validation, PASTA publish and gate, the edit page, the
  admin form, the API, and the migration.
- **Documentation and version:** user documentation, `docs/history.md` and release
  notes; version 2026.12.2.

## Out of Scope

- Deriving impact areas from C/I/A.
- Changing the five areas.
- Locking other fields on PASTA risks.
- Impact areas in the threat library or threat exports.
- Repairing the admin risk create and edit pages (follow-up).

## Open Questions

None.
