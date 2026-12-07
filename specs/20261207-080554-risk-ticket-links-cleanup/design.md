---
feature: 20261207-080554-risk-ticket-links-cleanup
status: planned
created: 2026-12-07
decisions:
  - 20261207-0807-risk-form-drops-label-and-discovered-on
  - 20261207-0955-poam-shows-risks-with-ticket-links-live
  - 20261207-1039-stale-residuals-repaired-during-upgrade
  - 20261207-1100-assessed-controls-cannot-be-deleted
  - 20261207-1101-residual-follows-removed-evidence
---

# Risk Form Ticket Links Cleanup

Part 1 is the form cleanup. [Part 2](#part-2-ticket-links-in-the-poam) adds risks
with ticket links to the POA&M. [Part 3](#part-3-residuals-follow-removed-evidence)
corrects residuals when an assessment is deleted. Parts 1 and 2 are implemented.

## Overview

In the General details card on `/risk/new` and `/risk/<id>/edit`, the ticket URL
input sticks out of the card, and the purpose of **Label** and **Discovered on**
is unclear. This feature makes the URL input fit and removes the other two
inputs. Both pages share one template. Stored data and the API stay as they are.

## User Stories

- As a risk manager, I want the ticket URL input to fit inside the card, so that
  I can paste and read a link.
- As a risk manager, I want only fields that I understand and need.

### Acceptance Scenarios

1. **Given** a 260px wide card, **then** every ticket row, including its remove
   button, stays inside the card.
2. **Given** the create or edit page, **then** there is no Label or Discovered on
   input, also not in rows added with "Add ticket link".
3. **Given** a new risk, **when** it is saved, **then** `discovered_on` is today.
4. **Given** a risk discovered on an earlier date, **when** it is edited and
   saved, **then** that date is unchanged.
5. **Given** a link labelled "JIRA-101", **when** the risk is saved without
   changing the URL, **then** the label is still "JIRA-101".
6. **Given** a link added on the form, **then** its label is "Ticket", and the
   API accepts the risk's `ticket_links` when they are sent back unchanged.
7. **Given** an empty row above a filled row, **then** the filled row is saved.
8. **Given** the same URL in two rows, **then** it is saved once, without an error.

## Components

### Form template (`risk/form.html`)

- A ticket row is one URL input plus the remove button. The input gets
  `flex-1 min-w-0` so it can shrink; the button gets `shrink-0`.
- All URL inputs share the name `ticket_link_urls`, so the script no longer has
  to renumber rows. Each input gets an `aria-label` (`risk.ticket.link_url`),
  because the placeholder is not a label.
- The Discovered on block is removed.

### Form class and routes (`forms.py`, `routes.py`)

- Remove `discovered_on` from `RiskForm`, not only from the template. If the
  field stayed, code reading it could overwrite the stored date with a default.
  Also remove the `date` import from `forms.py`, which nothing else there uses.
- `create()` sets `discovered_on` to today. `edit()` does not touch it.
- The admin register (`admin/routes.py`) uses the same `RiskForm`, so its create
  and edit routes get the same change. Its template never showed the field.
- `_parse_ticket_links_from_form` reads `getlist("ticket_link_urls")`, skips
  blanks, drops repeated URLs and looks up the stored label by URL. A URL without
  a stored label gets "Ticket", the label the code already uses for a legacy
  `ticket_url`. The API rejects empty labels. Dropping repeats matters because two
  rows with the same URL and label would violate the unique constraint.

### Translations

Remove `risk.ticket.link_label` from `en.json` and `nl.json`; nothing else uses it.

## Data Model

No changes and no migration. New links store "Ticket" in
`risk_ticket_links.label`.

## API/Interface

The JSON API is unchanged and still accepts `discovered_on` and labelled
`ticket_links`. No role, permission or audit changes.

## Testing

In `tests/test_risk_routes.py`:

- Change the ticket link tests to post `ticket_link_urls` and use the `login`
  fixture. They already fail on `main` because of their old login fixture.
- Remove the label length test for the form; the API test stays.
- Cover scenarios 2 to 8. Check scenario 1 in a browser.

## Release

Version `2026.12.1` if released in December 2026, with a `docs/history.md` entry
and release notes.

## Out of Scope

Existing issues, left as they are by choice:

- Ticket links saved on the form do not show on the risk card: the
  card data in `routes.py` only includes the legacy `ticket_url`.
- The form does not check the URL scheme. Fix this before links are shown on the
  card, because a `javascript:` URL would then be clickable. Part 2 checks the
  scheme when it shows links in the POA&M.

## Known Limitation

If a risk already has the same URL twice with different labels, saving the form
keeps only one of them.

## Open Questions

None.

## Part 2: Ticket links in the POA&M

### Overview

A risk with ticket links appears in the POA&M of every security plan that has one
of the risk's components in scope. The rows are read live from the risks and are
read-only. See decision `20261207-0955-poam-shows-risks-with-ticket-links-live`.

### User Story

- As a system owner, I want the tickets of my system's risks in the POA&M, so that
  the plan shows all improvement work without entering it twice.

### Acceptance Scenarios

9. **Given** a risk with two ticket links and a component in scope, **then** the
   POA&M page, the plan page and the export each show one row with the risk title,
   both links, the treatment owner, the due date and a "Risk" badge.
10. **Given** a risk with two components in the same scope, **then** it appears
    once. With components in two scopes, it appears in both plans.
11. **Given** a risk that is closed, has no ticket links or has no component in
    scope, **then** it is not shown.
12. **Given** a risk that is not mitigated, **then** its status is Open. Mitigated
    shows as Completed. Both count in the totals.
13. **Given** a plan without POA&M items but with such a risk, **then** the row is
    shown instead of the "no items" text.
14. **Given** a `javascript:` or malformed ticket link (such as `http://[`), **then**
    it is shown as text, not as a link, and the page still loads.
15. **Given** a risk with one ticket link, **when** the link is removed on the risk
    form and the risk is saved, **then** it is gone, also after saving again, and
    the risk is no longer in the POA&M.

### Components

**Helper in `ssp/services.py`.** Finds the risks for a scope and returns the row
data that all three templates use. It filters with `Risk.components.any(...)` and
`Risk.ticket_links.any()`, so a risk is never returned twice. Rows are sorted by
due date (no date last), then title. Each link is marked clickable only if it is
an absolute `http(s)` URL, the same rule as `validate_external_url`. A URL that
Python cannot parse is not clickable; the parser's error must not reach the page.

**Module ownership.** The SSP module owns the rows and only reads `Risk`, as the
plan's risk summary already does. A separate risk service would have one caller.
Changing ticket links stays in the risk module.

**Routes and templates.** `view`, `poam` and the export pass the rows to
`view.html`, `poam.html` and `print.html`. The rows follow the stored items.
The link text is the URL, because most labels are just "Ticket". Links open in a
new tab with `rel="noopener noreferrer"`; the export shows the URLs as text. On
the POA&M page, "Edit risk" replaces Edit and Delete.

**Removing the last ticket link (`risk/routes.py`).** When a risk has links and
the edit form posts none, the links and the legacy `ticket_url` are cleared. If
`ticket_url` stayed, the next save would turn it into a link again. A risk that
only has a legacy `ticket_url` still gets it converted on save.

### Data, Access and Audit

No schema change or migration. Access does not change: every logged-in user can
already open risks and plans. The export now contains risk titles and ticket URLs,
which matters when it is shared outside the organisation. Showing the rows writes
nothing, so there are no new audit events.

### Release

Part of `2026.12.1`; a branch raises the version once.

### Out of Scope

- Milestones, costs or resources on risk rows, and live Jira status.
- Merging a risk with a threat mitigation item about the same work. They are two
  rows.

## Part 3: Residuals follow removed evidence

### Overview

Approving a D/E/OE assessment lowers the residual of linked threat scenarios and
risks. Deleting that assessment does not raise it again, so the risk looks lower
than the evidence supports. This part recalculates on deletion, closes the same gap
for a cleared control function, and repairs existing records during the upgrade.

### User Story

- As a risk manager, I want the residual risk to go back up when the assessment
  behind it is deleted, so that I do not rely on evidence that no longer exists.

### Acceptance Scenarios

16. **Given** a scenario whose residual is lowered by one reviewed D/E/OE
    assessment, **when** that assessment is deleted, **then** the residual equals
    the inherent value and the linked risk follows. The same applies to a
    standalone risk.
17. **Given** an older reviewed D/E/OE assessment of the same control, **when** the
    newest is deleted, **then** the older one decides the residual.
18. **Given** a standard or not yet reviewed assessment, **when** it is deleted,
    **then** no residual changes.
19. **Given** an approved risk, **when** a deletion changes its residual, **then**
    the approval is reset and the change is audited with the deleted assessment.
20. **Given** a control whose function is cleared, **when** no other linked control
    has a function, **then** the residual is set to the inherent value. Otherwise it
    is recalculated from the other controls.
21. **Given** a control without a function, **when** it is edited, **then** manual
    residuals of linked records do not change.
22. **Given** a control with a self-assessment (CSA), **when** an admin deletes it, **then**
    it is kept and a message says to delete its assessments first. A bulk delete
    skips and names such controls and deletes the others.
23. **Given** a residual left too low by an earlier deletion, **when** the
    application is upgraded, **then** it is corrected. Running the repair again
    changes and audits nothing.
24. **Given** an active scenario whose linked risk was closed by hand, **when** a
    review, a deletion, a cleared function or the repair changes the residual,
    **then** the scenario is updated and the risk stays closed and unchanged.

### Components

**Deleting an assessment (`csa/routes.py`).** For a reviewed D/E/OE assessment,
`delete_assessment` keeps the control id, deletes, flushes and calls
`recalculate_residuals_for_controls` before the commit. The trigger is
`deleted_assessment_id`. The import stays inside the function, as in the review
code, because the risk module depends on CSA.

**Closed risks (`risk/services.py`).** `sync_scenario_to_risk` reopens a closed risk
when its scenario is active. `recalculate_residuals_for_controls` therefore skips
the sync when the linked risk is closed. Saving the scenario still syncs as today.

**Clearing a function (`risk/services.py`, `admin/routes.py`).**
`recalculate_residuals_for_controls` gets an option to reset a record to its
inherent values when none of its controls has a function. Only clearing a function
uses it. Other callers must not, because it would overwrite manual residuals.

**Deleting a control (`admin/routes.py`).** The single and bulk routes check for
CSAs through the control's templates before deleting. The bulk route's existing
messages are missing from both translation files and are added.

**Repair command (`scaffold/__init__.py`).** `flask recalculate-residuals` runs the
existing recalculation for all controls with a function and prints the number of
changed records. `docker/entrypoint.sh` and the Ansible `default_install` role run
it after `flask db upgrade`.

### Data, Access and Audit

No schema change or migration, and no role changes. Changes use the existing
`residual_recalculated_from_controls` event. New triggers are
`deleted_assessment_id` and, for the repair, `command`.

### Release

Part of `2026.12.1`; a branch raises the version once.

### Known Limitations

- The repair cannot correct a record that no longer has a control with a function.
  It looks the same as a record with a manual residual.
- The repair runs at every container start. It can reset approvals during a deploy.

### Out of Scope

- Archived scenarios and closed risks keep their residual, as with a review.
- Maturity assessments are still deleted along with their control.
- Unlinking the last control with a function on a form keeps the lowered residual
  as the starting point for manual entry.
- A warning in the delete dialog about affected risks.
