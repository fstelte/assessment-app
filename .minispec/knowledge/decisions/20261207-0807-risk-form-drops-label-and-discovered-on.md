---
type: decision
id: 20261207-0807-risk-form-drops-label-and-discovered-on
date: 2026-12-07
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/risk/templates/risk/form.html
  - scaffold/apps/risk/forms.py
  - scaffold/apps/risk/routes.py
  - scaffold/apps/admin/routes.py
tags: [risk, ui, ticket-links]
participants: [Ferry Stelte, Claude]
---

# The risk form drops the ticket Label and Discovered on inputs

## Context

On the risk form, the ticket link row is wider than the General details card,
and users do not know what **Label** and **Discovered on** are for.

- Label was meant as link text on the risk card, but the card data never
  includes `ticket_links`, so the label is only visible on the form and in the API.
- Discovered on only feeds the "Logged {date}" line on the risk card, the API,
  the audit log and the SQL export. Scores, deadlines and approval do not use it.

## Options Considered

- **A: Form cleanup only (chosen).** Fix the overflow and remove both inputs.
- B: A plus three fixes: show ticket links on the risk card, allow removing the
  last link, and accept only `http(s)` URLs on the form. Not chosen; the three
  issues are listed as out of scope in the design.

## Decision

Remove both inputs from the create and edit form. Keep the database columns and
the API fields. A new risk gets today's date. An edit leaves the stored date
alone. A link whose URL is unchanged keeps its stored label; a new or changed
URL gets the label "Ticket", as the legacy `ticket_url` conversion already does.
An empty label was rejected because the API refuses it, so a client could not
send back a risk it had just read.

## Consequences

### Positive
- ✅ The form is simpler and the URL input fits the card.
- ✅ No migration and no API change. Existing dates are kept.

### Negative
- ⚠️ A risk can no longer be backdated on the form, only through the API.
- ⚠️ All links added on the form have the same label. If the risk card shows ticket
  links later, it should show the URL for these.
