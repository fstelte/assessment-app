# Release notes: simpler ticket links on the risk form

Version `2026.12.1`.

## What's new

- **Ticket links fit inside the card.** On the risk create and edit pages
  (`/risk/new` and `/risk/<id>/edit`, **General details**), each ticket link is
  now one URL box with a remove button. The box no longer sticks out of the card.
- **Label is removed from the form.** The label was not shown on the risk card.
- **Discovered on is removed from the form.** A new risk gets today's date. The
  date is still shown on the risk card as "Logged …".

## Who can do what

Nothing changes.

## Behaviour changes to be aware of

- **Backdating a risk is only possible through the API** (`discovered_on`).
  Editing a risk on the risk or admin pages keeps its stored date.
- **Labels of ticket links.** An existing link keeps its label as long as its URL
  does not change. A new or changed link gets the label `Ticket`. Labels are
  visible in the API, where they can still be set.
- An empty row between ticket links no longer causes the links below it to be
  lost. A URL that is entered twice is saved once.

## Upgrade

- No database migration, settings or environment variables.
- The API is unchanged.
- Scripts that post to the HTML form must send `ticket_link_urls` instead of
  `ticket_label_N` and `ticket_url_N`.
- Translation key `risk.ticket.link_label` is removed (en, nl).

## Known limitations and follow-ups

These existed before this release:

- Ticket links added on the form do not show on the risk card.
- The last ticket link of a risk cannot be removed on the form.
- The form does not check that a ticket link starts with `http://` or `https://`.
  Fix this before ticket links are shown on the risk card.
