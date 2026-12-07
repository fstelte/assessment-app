# Release notes: simpler ticket links, also in the POA&M, and corrected residual risks

Version `2026.12.1`.

## What's new

- **Ticket links fit inside the card.** On the risk create and edit pages
  (`/risk/new` and `/risk/<id>/edit`, **General details**), each ticket link is
  now one URL box with a remove button. The box no longer sticks out of the card.
- **Label is removed from the form.** The label was not shown on the risk card.
- **Discovered on is removed from the form.** A new risk gets today's date. The
  date is still shown on the risk card as "Logged …".
- **Risks with ticket links appear in the POA&M.** A security plan shows every risk
  that is not closed, has a ticket link and has a component in the plan's scope.
  The rows are marked **Risk** and appear on the POA&M page, the plan page and in
  the export. They are read-only and always show the current risk. A mitigated
  risk shows as Completed, any other as Open.
- **The last ticket link can be removed** on the risk edit page. Before, it came
  back after saving.
- **Deleting an assessment corrects the residual risk.** When a reviewed D/E/OE
  assessment is deleted, the residual of linked threat scenarios and risks is
  recalculated. Before, it stayed as low as if the control was still assessed.
- **Clearing a control's function corrects the residual risk.** If no other linked
  control has a function, the residual goes back to the inherent value and can be
  edited by hand.
- **Deleting a control that has self-assessments shows a clear message** instead of
  a server error. Delete its assessments first.

## Who can do what

No roles or permissions change. Every logged-in user could already open both risks and security
plans.

## Behaviour changes to be aware of

- **Backdating a risk is only possible through the API** (`discovered_on`).
  Editing a risk on the risk or admin pages keeps its stored date.
- **Labels of ticket links.** An existing link keeps its label as long as its URL
  does not change. A new or changed link gets the label `Ticket`. Labels are
  visible in the API, where they can still be set.
- An empty row between ticket links no longer causes the links below it to be
  lost. A URL that is entered twice is saved once.
- **SSP exports now contain risk titles and ticket URLs.** Check this before you
  share an export outside the organisation.
- **POA&M totals can go up after the upgrade**, because existing risks with ticket
  links are included right away.
- A risk and a threat mitigation about the same work are two rows in the POA&M.
- Link fields in the security plan forms reject a malformed URL such as `http://[`
  instead of failing with a server error.

- **Residual risks can go up and approvals can be reset.** This happens when a
  reviewed D/E/OE assessment is deleted, when a control's function is cleared, and
  once during this upgrade. A corrected risk that was approved goes back to
  **Awaiting approval**.
- Approving or deleting an assessment no longer reopens a risk that was closed by
  hand.

## Upgrade

- **Residuals left too low by earlier deletions are corrected automatically.** Docker
  and the Ansible roles run `flask recalculate-residuals` after the migrations. If you
  run migrations by hand outside the container, run this command afterwards.
- The command prints how many records changed. To see which ones, look in the audit
  log for `residual_recalculated_from_controls` with the trigger
  `recalculate-residuals`. Tell risk owners that they may have to approve again.
- The container runs the command at every start. If it fails, the container does not
  start.
- No database migration, settings or environment variables.
- The API is unchanged.
- Scripts that post to the HTML form must send `ticket_link_urls` instead of
  `ticket_label_N` and `ticket_url_N`. Posting the edit form without any
  `ticket_link_urls` removes the risk's ticket links.
- Translation key `risk.ticket.link_label` is removed (en, nl).

## Known limitations and follow-ups

- The upgrade cannot correct a threat scenario or risk that no longer has a control
  with a function, because its residual looks the same as one entered by hand. If you
  deleted controls or cleared functions before, check those residuals yourself.
- Unlinking the last control with a function from a scenario or risk keeps the lowered
  residual, as the starting point for manual entry.
- Maturity assessments are still deleted along with their control.

These existed before this release:

- Ticket links added on the form do not show on the risk card.
- The form does not check that a ticket link starts with `http://` or `https://`.
  The POA&M shows other links as text. Fix this before ticket links are shown on
  the risk card.
