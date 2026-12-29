---
type: decision
id: 20261226-2340-remove-unused-bia-pdf-task
date: 2026-12-26
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/bia/tasks.py
  - scaffold/apps/bia/routes.py
tags: [bia, cleanup]
participants: [Ferry Stelte, Claude]
---

# Remove the unused BIA PDF task

## Context

`scaffold/apps/bia/tasks.py` had a background task that made a PDF. No route started it. `GET /bia/export/status/<job_id>` reported on it.

## Options Considered

- **A: Remove the task and the status route (chosen).**
- B: Convert the task to WeasyPrint. Rejected: code that nothing uses or tests.

## Decision

- Both are removed. The queued export of threat models stays.

## Consequences

### Positive
- ✅ Less code to maintain.

### Negative
- ⚠️ A script outside the app that called the status route gets a 404.

## Related Decisions

- [[20261226-2300-pdf-export-weasyprint-no-browser]]
