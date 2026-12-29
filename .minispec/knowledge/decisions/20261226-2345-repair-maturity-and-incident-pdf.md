---
type: decision
id: 20261226-2345-repair-maturity-and-incident-pdf
date: 2026-12-26
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/maturity/
  - scaffold/apps/incident/
tags: [pdf, maturity, incident]
participants: [Ferry Stelte, Claude]
---

# Repair the maturity and incident PDFs

## Context

The standard PDFs have to look like before, but two were broken. The maturity PDF had no styling. The incident PDF had dark text on dark cards and showed translation keys.

## Options Considered

- **A: Repair both (chosen).**
- B: Copy the defects.

## Decision

- Both routes pass the stylesheet and the theme the way the other exports do.
- The missing labels are in the English and Dutch translations.

## Consequences

### Positive
- ✅ Both reports can be read, in the theme of the user.

### Negative
- ⚠️ These two cannot be compared with their old versions; they were checked by eye.

## Related Decisions

- [[20261226-2300-pdf-export-weasyprint-no-browser]]
