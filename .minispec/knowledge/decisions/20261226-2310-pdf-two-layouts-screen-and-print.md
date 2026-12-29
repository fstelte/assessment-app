---
type: decision
id: 20261226-2310-pdf-two-layouts-screen-and-print
date: 2026-12-26
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/core/pdf_export.py
  - scaffold/templates/pdf/
  - docs/pdf_export.md
tags: [pdf, configuration, deployment]
participants: [Ferry Stelte, Claude]
---

# Two PDF layouts: screen and print

## Context

The standard PDFs have to look like before. A deployment also has to be able to use its own house style for all 14 routes, without a new image. The export HTML consists of Tailwind classes that already fix the look, so another stylesheet alone is not enough.

## Options Considered

- **A: Two layouts with one renderer: the existing templates, and print templates with class names that say what something is (chosen).**
- B: Only print templates. Rejected: changes every standard PDF.
- C: A second stylesheet over the export HTML. Rejected: cannot undo the Tailwind classes.

## Decision

- `PDF_EXPORT_LAYOUT` is `screen` (default) or `print`.
- `PDF_EXPORT_CUSTOM_DIR` names a read-only folder with `pdf_print.css`, `templates/` and `fonts/`.
- Only print templates can be replaced, never a page of the app.
- Fonts of the folder reach WeasyPrint through fontconfig, for print documents only.
- Wrong settings stop the start.

## Consequences

### Positive
- ✅ A house style needs no new image, and its material stays out of the repository.
- ✅ The standard PDFs do not change when a folder with fonts is mounted.

### Negative
- ⚠️ Each export has two templates; a change in content has to be made in both.
- ⚠️ The class names are an agreement with deployments and cannot change freely.

## Related Decisions

- [[20261226-2300-pdf-export-weasyprint-no-browser]]
- [[20261226-2350-standard-pdf-keeps-the-fonts-of-the-current-exports]]
