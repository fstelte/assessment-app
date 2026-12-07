---
type: decision
id: 20261207-0955-poam-shows-risks-with-ticket-links-live
date: 2026-12-07
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/ssp/routes.py
  - scaffold/apps/ssp/services.py
  - scaffold/apps/ssp/templates/ssp/poam.html
  - scaffold/apps/ssp/templates/ssp/view.html
  - scaffold/apps/ssp/templates/ssp/print.html
tags: [ssp, poam, risk, ticket-links]
participants: [Ferry Stelte, Claude]
---

# The POA&M shows risks with ticket links live, as read-only rows

## Context

A risk can have several ticket links. When one of its components is in the scope
of a security plan, those links should appear in that plan's POA&M. Stored POA&M
items have one `jira_url` and no relation to risks. A risk can have components in
several scopes, so it can belong in more than one plan.

## Options Considered

### Option 1: Show risks live
- ✅ Always matches the risk, including changed links
- ✅ Covers existing risks and risks in several plans, without a migration
- ❌ No milestones, costs or separate status on these rows

### Option 2: Copy risks into stored POA&M items
- ✅ Items can have milestones and costs, and stay on record
- ❌ Needs a migration, a backfill and storage for multiple links
- ❌ Every place that changes a risk must sync it, and a sync can overwrite
  manual edits

## Decision

We chose **Option 1**. The POA&M shows one read-only row per risk with ticket
links: the risk title, all its links, the treatment owner and the due date. The
row is changed by editing the risk. This fits 20261118-1510: POA&M items stay
minimal and the work is tracked in Jira.

### Status of a row

- Not mitigated: **Open**. Mitigated: **Completed**. Closed: not shown. This
  matches the plan's risk summary, which counts mitigated risks and skips closed
  ones.
- Rejected: showing closed risks as Completed, because a risk can be closed
  without being fixed. Rejected: hiding mitigated risks, because the plan would
  then never show progress.
- In progress and Delayed are not derived: a risk does not record whether work
  has started, and the due date is already in the row.

## Consequences

### Positive
- ✅ No sync code and no schema change

### Negative
- ❌ The POA&M keeps no history of these rows of its own; a closed risk
  disappears from the plan
