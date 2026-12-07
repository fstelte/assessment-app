---
feature: 20261207-080554-risk-ticket-links-cleanup
status: in-progress
created: 2026-12-07
chunk_size: adaptive
total_tasks: 3
estimated_lines: 190
---

# Risk Form Ticket Links Cleanup: Tasks

## Overview

Make the ticket URL input fit inside the General details card, and remove the
Label and Discovered on inputs from the risk form. Stored data and the API stay
as they are. See `design.md` and decision
`20261207-0807-risk-form-drops-label-and-discovered-on`.

Tests are part of each task and go into `tests/test_risk_routes.py`.

## Task List

### Core Implementation

#### Task 1: Remove Discovered on from the form
- **Estimate:** ~50 lines
- **Files:** `scaffold/apps/risk/forms.py`, `scaffold/apps/risk/routes.py`,
  `scaffold/apps/risk/templates/risk/form.html`, `scaffold/apps/admin/routes.py`,
  `tests/test_risk_routes.py`, `tests/test_risk_approval.py`,
  `tests/test_control_function_residual.py`
- **Description:**
  - Remove `discovered_on` from `RiskForm` and its block from the template. Remove
    the unused `date` import from `forms.py`.
  - In `create()` and the admin `create_risk()`, set `discovered_on` to today and
    drop the `is None` fallback after it.
  - In `edit()` and the admin `edit_risk()`, remove the `discovered_on` assignment.
  - Remove `discovered_on` from the form payloads in the three test files. Keep
    it where tests create a `Risk` directly or call the API.
- **Depends on:** None
- **Acceptance:** Design scenario 2 (Discovered on), 3 and 4. A risk edited
  through `/admin/risks/<id>` also keeps its date.
- **Evidence:** New tests pass for the missing input, today's date on create, and
  an unchanged earlier date after an edit through both routes. No
  `form.discovered_on` is left in `scaffold/`.

#### Task 2: Ticket links as URL-only rows
- **Estimate:** ~120 lines, mostly tests and removed markup
- **Files:** `scaffold/apps/risk/templates/risk/form.html`,
  `scaffold/apps/risk/routes.py`, `scaffold/translations/en.json`,
  `scaffold/translations/nl.json`, `tests/test_risk_routes.py`
- **Description:**
  - Each row is a URL input named `ticket_link_urls` (`flex-1 min-w-0`, with an
    `aria-label`) and a `shrink-0` remove button. Change the saved rows, the empty
    row and the row built by the script.
  - Remove the row renumbering from the script.
  - `_parse_ticket_links_from_form` reads the URL list, skips blanks, drops
    repeated URLs and keeps the stored label of a known URL. Other URLs, and known
    ones with an empty label, get "Ticket". It needs the risk's current links for
    that; on create there are none.
  - Leave the hidden legacy `ticket_url` field and its fallback as they are.
  - Remove `risk.ticket.link_label` from both translation files.
  - Move the ticket link form tests to the `login` fixture and `_manual_form`, and
    post `ticket_link_urls`. Remove the form's label length test.
- **Depends on:** Task 1 (same files)
- **Acceptance:** Design scenarios 1, 2 (Label) and 5 to 8.
- **Evidence:** The ticket link form tests pass, including kept label, default
  label with an API round trip, blank row and repeated URL. A browser check at a 260px card width, in English and Dutch,
  shows saved and added rows inside the card, and adding and removing rows works.

### Release

#### Task 3: Version, docs and full test run
- **Estimate:** ~20 lines
- **Files:** `pyproject.toml`, `docs/history.md`,
  `specs/20261207-080554-risk-ticket-links-cleanup/release-notes.md`
- **Description:**
  - Set the version to `2026.12.1`, or the next free number if another feature
    was released in December first.
  - Add the history entry and release notes. Name the behaviour change: a risk
    can only be backdated through the API.
  - Run `graphify update .` where graphify is installed.
- **Depends on:** Tasks 1 and 2
- **Acceptance:** The version is the same in all three files.
- **Evidence:** The full `pytest` run has no failures that are not also on `main`.

## Notes

- **Failing tests on `main`:** before any change, 9 tests in
  `test_risk_routes.py`, 6 in `test_risk_api.py` and 2 in `test_risk_actions.py`
  fail. The ones in `test_risk_routes.py` use the `admin_user` fixture, which returns a detached
  user and logs in with a password, while password login now forces MFA
  enrolment. Task 2 repairs the ticket link form tests. The other failures are
  not part of this feature.
- **No parallel tasks:** tasks 1 and 2 change the same files.
- **Out of scope:** showing ticket links on the risk card, removing the last
  ticket link, and checking the URL scheme on the form (see `design.md`).

## Progress

- [x] Task 1: Remove Discovered on from the form
- [ ] Task 2: Ticket links as URL-only rows
- [ ] Task 3: Version, docs and full test run
