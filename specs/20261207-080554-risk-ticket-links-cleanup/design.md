---
feature: 20261207-080554-risk-ticket-links-cleanup
status: implemented
created: 2026-12-07
decisions:
  - 20261207-0807-risk-form-drops-label-and-discovered-on
---

# Risk Form Ticket Links Cleanup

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
- Removing the last ticket link has no effect, because an empty list is ignored.
- The form does not check the URL scheme. Fix this before links are shown on the
  card, because a `javascript:` URL would then be clickable.

## Known Limitation

If a risk already has the same URL twice with different labels, saving the form
keeps only one of them.

## Open Questions

None.
