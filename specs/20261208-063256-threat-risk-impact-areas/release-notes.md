# Release notes: impact areas come from the threat model

Version `2026.12.2`.

## What's new

- **Impact areas on threat scenarios.** The scenario form has an **Impact areas** field
  with the same five choices as a risk: Operational, Financial, Regulatory,
  Human & safety and Privacy. The scenario page shows the selected areas.
- **Impact areas on PASTA risk conclusions.** The scoring form has the same field.
- **The risk follows the threat model.** A risk gets its impact areas from its threat
  scenario when the scenario is saved, or from its PASTA conclusion when that is
  published. On the risk edit page (`/risk/<id>/edit`) they are read-only, with a link
  to the scenario or the PASTA model.
- **Readable reasons when a PASTA conclusion cannot be published.** Before, the page
  showed internal codes such as `pasta.risk_conclusion.blocked.missing_scores`.

Risks that were entered by hand work as before.

## Who can do what

**This changes who can set impact areas on risks from a threat model.** Before, any
logged-in user could set them on the risk. Now only admins and assessment managers
can, in the threat model. The roles themselves do not change.

## Behaviour changes to be aware of

- **A scenario with treatment Mitigate needs at least one impact area.** You may have
  to select one when you next edit an older scenario.
- **A PASTA conclusion needs at least one impact area** before it can be saved or
  published. This also applies to conclusions that were scored before the upgrade.
- **Changing a PASTA risk's areas takes two steps:** change the conclusion, then publish
  it again.
- **The admin risk form and the API do not change these areas.** `PUT /api/risks/<id>`
  ignores `impact_areas` for these risks and does not return an error. The response
  shows the actual areas.
- A change of impact areas does not reset a risk owner's approval, as before.

## Upgrade

- Migration `20261208_0001` adds an `impact_areas` column to `threat_scenarios` and
  `pasta_risk_conclusions`. It copies the areas already chosen on linked risks to their
  scenario or conclusion, so no choices are lost.
- A downgrade removes both columns. The risks keep their areas.
- No settings or environment variables.

## Known limitations and follow-ups

- Scenarios whose risk had no impact areas still have none after the upgrade. Select
  them on the scenario.
- Threat model exports and the threat library do not contain impact areas.

This existed before this release:

- The admin pages to create or edit a risk (`/admin/risks/create` and
  `/admin/risks/<id>`) give a server error when opened. Use the risk workspace instead.
