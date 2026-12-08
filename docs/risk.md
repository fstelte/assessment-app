# Risk Assessment Workspace

The risk module provides a single workspace for tracking identified risks across Business Impact Analysis (BIA) components, linking CSA controls, and tuning the severity matrix that feeds dashboards and exports.

## Access & Roles

- Any signed-in user can open the risk workspace (`/risk`), the Risk overview (`/risk/overview`), `/risk/new` and `/risk/<id>/edit`. The **Sync from threats** button is only shown to the `admin` and `assessment_manager` roles; the endpoint itself only requires a signed-in user.
- The API under `/api/risks` requires a fresh login and the `admin` role.
- The admin-only `/admin/risk-thresholds` endpoint lets privileged users tune the severity matrix.

## Prerequisites

1. **Eligible BIA components** – a component must belong to a context scope where at least one of the `risk_assessment_*` flags is enabled. These components populate the multi-select on the risk form.
2. **CSA control catalogue** – mitigation workflows rely on CSA control metadata (`domain`, `section`, `description`) so the catalogue should be imported or created before launching the risk workspace.
3. **Severity thresholds** – populate `risk_severity_thresholds` with non-overlapping ranges (for example Low 1–5, Moderate 6–10, High 11–15, Critical 16–25). The UI exposes helpers to adjust the ranges later.

## Capturing a Risk

1. Navigate to `/risk` and select **New risk**.
2. Provide a short title and detailed description. The form enforces a 255-character limit for titles and requires descriptions to capture the scenario and trigger.
3. Select the impact and chance weights. The impact dropdown mirrors the BIA consequence scale (`Insignificant`, `Minor`, `Moderate`, `Major`, `Catastrophic`) and the score remains `impact_weight * chance_weight`; severity is resolved using the configured thresholds.
4. Choose one or more impact areas (`Operational`, `Financial`, `Regulatory`, `Human & Safety`, `Privacy`). These drive the chips rendered on the dashboard and provide context for downstream reporting.
5. Link every affected component. Only risk-enabled BIA components are listed. If no options appear, update the BIA context to enable one of the risk flags.
6. Choose a treatment strategy. When selecting **Mitigate**, the form and API both require at least one CSA control reference. Accept/Avoid/Transfer strategies can omit the control.
7. Optionally assign a treatment owner, due date, and supporting plan text before saving. The owner is also the person who approves the risk (see below).

### Ticket links and discovery date

Under **Ticket links**, paste the URL of each related ticket, one per row. Links added on the form get the label `Ticket`; other labels can be set through the API. The discovery date is set to today when the risk is created and can only be changed through the API (`discovered_on`).

A risk with ticket links also appears in the POA&M of each security plan that has one of its components in scope, until the risk is closed (see [ssp.md](ssp.md#poam)).

### Changing a risk's components

On the edit page (`/risk/<id>/edit`), **Related components** lists the components the risk is linked to. Remove one with its **×** button. To link more, select **Add component**: an overlay lists the eligible components that are not linked yet, as "BIA - component", with a search box. Tick the ones you need and select **Add**. **Cancel**, Esc or a click outside the overlay closes it without changes. Nothing is stored until you save the risk, and a manual risk needs at least one component. The **New risk** page still uses a multi-select.

For a **threat-linked risk**, the list is read-only. Its components come from the scenario's **Threatened assets** (matched by name to components in the threat model's BIA), and every sync applies them again. Select **Open scenario** under the list to go to the scenario. Users with the `admin` or `assessment_manager` role can edit its threatened assets there, with the same list and an **Add asset** overlay. A scenario must keep at least one threatened asset. Saving it with none is refused, except for old scenarios that only have the legacy single asset.

### Impact areas of risks from a threat model

For risks that come from a threat scenario or a PASTA conclusion, the **impact areas are set in the threat model** and are read-only on the risk edit page. A note under the field links to the scenario or the PASTA model. Only users with the `admin` or `assessment_manager` role can change them there.

- **Threat scenario:** select the areas under **Impact areas** on the scenario form. At least one is required when the treatment is **Mitigate**, because only those scenarios become a risk. Saving the scenario updates the risk.
- **PASTA conclusion:** select at least one area on the scoring form. The risk changes when the conclusion is published again.

Every sync or publish makes the risk's areas equal to those in the threat model. An older scenario without areas gives a risk without areas until someone selects them on the scenario. If the scenario or conclusion is deleted, the areas can be edited on the risk again.

### Owner of threat-linked risks

For risks that come from a threat scenario or a PASTA conclusion, the **owner is set by the threat**: the scenario's owner, or the threat model's owner when the scenario has none (PASTA risks always use the threat model's owner). Every sync applies it again. If neither is set, the risk owner is cleared. You can still change the owner on the risk, but the next threat sync overwrites it, and the owner field says so. To change the owner permanently, change it on the scenario or threat model. Existing linked risks pick up the threat owner at their next sync, for example with **Sync from threats** on the workspace.

## Workspace and Overview

- **The risk workspace (`/risk`) lists open risks only.** A risk leaves it as soon as it is closed: by hand with **Close & archive**, or by the threat sync when its scenario is Accepted or Closed or isn't treated by Mitigate. The cards, summary figures, matrix and approval counts only cover open risks. When every risk is closed, the workspace shows "No open risks." with a link to the closed risks on the overview.
- **Cards are collapsed** to one line by default: severity, title, actual score, approval state, due status and the **Mitigated** marker. Click a card to open it, or use **Expand all** and **Collapse all**. A link to `/risk/#risk-<id>` opens that card.
- **The Risk overview (`/risk/overview`)** lists every risk, open and closed, in a table. The columns are severity, title (with a **Threat** or **PASTA** label), actual score, treatment, owner, approval state, BIA and status. Open risks come first, then by highest actual score, then by title. A closed and mitigated risk shows "Closed on D".

| Filter | Values |
|---|---|
| `status` | `all` (default), `open`, `closed`; any other value means `all` |
| `bia` | A BIA id, repeatable (`?bia=3&bia=7`); unknown ids are ignored |

### Reopening a Closed Risk

Open the risk from the overview. Its edit page shows a **This risk is closed** banner with the closing date.

- **Manual and PASTA risks:** click **Reopen risk**. Republishing a PASTA conclusion also reopens its risk.
- **Threat-linked risks:** there is no button. They reopen when their threat scenario no longer closes them, because opening the edit page re-syncs the risk from its scenario. If the scenario has been reopened already, the page opens with the risk open.

## Owner Approval

The risk's owner (the **Owner** field, `treatment_owner_id`) signs off on the risk's assessment and treatment.

- **What is approved:** chance, impact and treatment, plus the residual chance, residual impact and **Mitigated** marker when they are set.
- **Who can decide:** only the owner, from the **Owner approval** panel at the top of `/risk/<id>/edit`. Admins and managers cannot decide on the owner's behalf; they can reassign the owner instead. A risk without an owner shows **No owner** and cannot be approved.
- **Approve or reject:** a comment is optional when approving and required when rejecting (max. 2000 characters). The owner can change a decision at any time; each decision is recorded separately.
- **Reset:** changing the chance, impact, treatment, residual values, Mitigated marker or owner puts the risk back to **Awaiting approval**, whether the change comes from the risk form, the admin register, the API, the threat-scenario sync or a PASTA publish. Edits to the title, description, tickets, components, controls, impact areas, due date or treatment plan, and closing or reopening the risk, keep the decision.
- **After a reset** the panel shows the last rejection ("Previously rejected by … on …") so whoever revises the risk can see why. This reason comes from the audit log.
- **Changed while open:** if a material field changes while the owner has the page open, the decision is refused with "This risk changed since you opened it" and the owner reviews it again.

### Finding Risks to Decide

The dashboard's **Approval** filter lists open risks only and combines with the BIA filter (for example `/risk/?approval=mine&bia=3`):

| Filter | Shows |
|---|---|
| `mine` – Awaiting my approval (n) | Risks you own with no decision or a rejection |
| `awaiting` – Awaiting approval | Risks that have an owner but no decision |
| `rejected` – Rejected | Rejected risks |

Every card shows its approval state: **Awaiting approval**, **Approved**, **Rejected** or **No owner**.

### Audit Events

| Event | When |
|---|---|
| `risk_approved` / `risk_rejected` | The owner decides; includes the comment and the approved chance, impact, treatment, residual values and actual score |
| `risk.updated` | Generic field audit; a reset shows `approval_*` fields changing to empty |
| `residual_recalculated_from_controls` | A D/E/OE review, the deletion of a reviewed D/E/OE assessment, a control function change, an import or the repair command moved the computed residual; includes the trigger and the before/after values |
| `risk_synced_from_threat` | Threat sync, listing the changed fields (including `treatment_owner_id` when the threat owner changed); `approval_reset: true` when the sync voided a decision |

## Residual Computed from Controls

When a standalone risk links a CSA control that has a CSF function, the residual chance and impact are computed: the inherent value minus the strongest linked control per axis (Govern/Identify/Protect/Detect → chance, Respond/Recover → impact), by 0, 1 or 2 from the control's latest reviewed D/E/OE assessment, never below the lowest level. The residual selects are then read-only and a panel shows the breakdown. This applies to the risk form, the admin register and the API; a residual posted through the API is replaced by the computed one. Threat-linked risks get the residual of their scenario through the sync.

Residuals are recalculated on save, when a D/E/OE assessment of a linked control is approved, when a reviewed one is deleted, and when a control's function changes. Each change is audited as `residual_recalculated_from_controls` with its trigger (`assessment_id`, `deleted_assessment_id`, `control_id`, `control_import` or `command`). Because the residual is a material field, such a recalculation puts an approved risk back to **Awaiting approval**.

- **Deleted assessment:** the next newest reviewed D/E/OE assessment of the control counts. If there is none, the control no longer lowers the residual.
- **Cleared function:** if no other linked control has a function, the residual is set to the inherent chance and impact, and is manual from then on.
- **Closed risks:** a recalculation does not change or reopen a closed risk. If the risk is linked to a threat scenario, only the scenario is updated.
- **Repair command:** `flask recalculate-residuals` recalculates every open record that links a control with a function. It runs after each upgrade (see the [deployment guide](deployment.md#residual-repair-after-an-upgrade)) and leaves correct records and manual residuals alone.

## Selecting CSA Controls for Mitigation

- Use the CSA domain identifier to match the control to the risk scenario. The dropdown is ordered by domain to make ISO/IEC 27002 references easy to spot.
- Always confirm that the control description aligns with the treatment plan. The system stores `domain`, `section`, and `description` so reviewers can validate the linkage from the risk dashboard.
- If the appropriate control does not exist, coordinate with CSA administrators to create it before finalising the risk entry. Mitigation submissions without a linked control are blocked by both the UI and API.
- Consider documenting how the control mitigates the risk directly within the treatment plan text—this helps auditors trace the reasoning without leaving the workspace.

## Configuring Severity Thresholds

1. Open `/admin/risk-thresholds` (admin role required).
2. Each severity renders its own form with `Min score` and `Max score` inputs. Enter new bounds and click **Save range** for the specific severity you are updating.
3. Overlapping ranges are rejected with `Thresholds cannot overlap` errors to maintain a clean severity matrix. Adjust adjacent ranges until every `min_score` is greater than the previous `max_score`.
4. Successful updates flash `Severity range for <severity> updated.`; the risk dashboard reflects the change immediately.

## API Usage

- `GET /api/risks` returns an array of serialized risks including derived `score`, `severity`, component snapshots, and CSA control metadata. Responses now expose a `controls` array plus a legacy `control` key for backwards compatibility.
- `POST /api/risks` and `PUT /api/risks/<id>` enforce the same validation rules as the UI, including the mandatory CSA control when `treatment` equals `mitigate`. Provide the list under `csa_control_ids`; the legacy `csa_control_id` field remains accepted for single-value clients.
- For a risk that comes from a threat scenario or PASTA conclusion, `PUT` ignores `impact_areas` and does not require it. The response shows the actual areas. Change them in the threat model.
- `DELETE /api/risks/<id>` removes the record and cascades component links/impact areas.
- Approval fields are read-only: responses include `approval_status`, `approval_state` (`no_owner`, `awaiting`, `approved`, `rejected`), `approval_decided_at`, `approval_decided_by` and `approval_comment`. `POST` and `PUT` ignore them; there is no API to approve or reject.
- A `PUT` without `treatment_owner_id` clears the owner, which also resets the approval. Always send the owner when updating a risk.

## Troubleshooting

- **No components in the selector** – ensure at least one BIA context scope has a risk flag enabled and contains components.
- **"Add component" says everything is already selected** – every eligible component is linked to the risk already. Components only appear when their BIA context has a risk flag enabled.
- **No Add or × buttons on a risk's components** – the risk is linked to a threat scenario. Change the scenario's threatened assets instead (**Open scenario** under the list).
- **"Select at least one threatened asset." when saving a scenario** – every threatened asset was removed. Add at least one with **Add asset**.
- **Impact areas on a risk cannot be changed** – the risk comes from a threat scenario or PASTA conclusion. Follow the link under the field and change them there. For PASTA, publish the conclusion again.
- **"Select at least one impact area when the treatment is Mitigate." when saving a scenario** – select an area under **Impact areas**. Scenarios from before version 2026.12.2 may not have one yet.
- **CSA control required errors** – select at least one control whenever the treatment is `mitigate`. The error string is `Select at least one CSA control when the treatment strategy is Mitigate.`
- **Overlapping severity ranges** – update the surrounding ranges so `max_score` for one severity is strictly less than the `min_score` of the next severity.
- **403 errors on `/risk`** – the workspace only requires a signed-in user; check that the session hasn't expired. The `/api/risks` endpoints also require the `admin` role and a fresh login.
- **A risk disappeared from the workspace** – it was closed, by hand or by the threat sync. Find it on the Risk overview (`/risk/overview?status=closed`) and reopen it from its edit page.
- **403 when approving or rejecting** – only the user set as the risk's owner can decide, and admins are not exempt. Assign the right owner first.
- **Approval went back to "Awaiting approval"** – a material field (chance, impact, treatment, residual values, Mitigated, owner) changed. The audit log shows which change and who made it; threat-linked risks can be reset by the scenario sync. A deleted assessment, a cleared control function or an upgrade can also change the residual.
- **The owner I set on a threat-linked risk came back to someone else** – the owner of a threat-linked risk comes from the scenario (or its threat model) and every sync applies it again. Change the owner on the scenario instead.

## PASTA Risk Publication

Risk items can be created automatically from a completed PASTA threat model analysis (stage 7). The publication workflow treats the PASTA model as the source of truth.

### Publication Gates

A stage-seven `PastaRiskConclusion` must satisfy all of the following before publishing:

1. `likelihood_score` and `impact_score` are both set (1–5 scale).
2. `overall_score` has been derived (saved via the scoring form).
3. At least one impact area is selected.
4. The parent `PastaFinding` has a non-empty `description` (serves as the risk narrative).
5. The finding status is not `needs_revalidation`.
6. The parent `PastaStageRecord` (stage 7) is not in `needs_revalidation` state.

### Publication Flow

1. Open the PASTA model detail page.
2. In stage 7, locate a `risk_conclusion` finding and click **Add Scores** (or **Edit Scores**).
3. Set likelihood and impact (1–5), select the impact areas, choose a treatment strategy, and optionally add publication notes.
4. Save — the overall score is derived from the likelihood × impact matrix (`compute_pasta_overall_score`).
5. If all gates pass, click **Publish to Risk Workspace** — this calls `publish_pasta_conclusion_to_risk`.
6. The linked risk workspace entry is created (or refreshed on republish). The `published_risk_id` FK on the conclusion points to it.
7. Republishing after a source update refreshes the existing Risk row rather than creating a duplicate.

### Dashboard Integration

Risk items that originate from a PASTA model display a **PASTA source** badge on the risk dashboard with a direct link back to the originating `PastaRiskConclusion` scoring form.

### Publication State Values

| State | Meaning |
|---|---|
| `not_published` | Conclusion exists but has not been published to the risk workspace. |
| `published` | Conclusion has been successfully published; `published_risk_id` is set. |
| `needs_revalidation` | An upstream PASTA stage was updated after publication; the conclusion must be reviewed and republished. |
