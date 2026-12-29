---
type: decision
id: 20261226-2300-pdf-export-weasyprint-no-browser
date: 2026-12-26
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/core/pdf_export.py
  - scaffold/core/pdf/
  - pyproject.toml
tags: [pdf, security, dependencies]
participants: [Ferry Stelte, Claude]
---

# WeasyPrint makes the PDFs, without a browser

## Context

PDFs were made by Playwright with Chromium. Most scanner findings of the app image came from that browser, it ran as root without a sandbox, and Playwright has no build for Alpine.

## Options Considered

- **A: WeasyPrint, a Python library that lays out HTML and CSS (chosen).**
- B: Chromium from Alpine. Rejected: a weaker build, one maintainer, about 274 OS packages.
- C: Keep Playwright on a glibc image. Rejected: keeps the browser and its findings.

## Decision

- `html_to_pdf_bytes(html)` stays the one entry point.
- Only `data:` addresses are loaded, without exception. No script runs.
- WeasyPrint is pinned to one exact version.

## Consequences

### Positive
- ✅ No browser or Node in the image; SSRF and script execution are not possible any more.
- ✅ PDFs are ready in less than two seconds.

### Negative
- ⚠️ The Tailwind stylesheet has to be rewritten for WeasyPrint, and four private width functions are corrected. Tests guard both; an upgrade is a deliberate step.
- ⚠️ Small differences with the old PDFs remain; the release notes list them.

## Related Decisions

- [[20261226-2305-alpine-pinned-base-images]]
- [[20261226-2310-pdf-two-layouts-screen-and-print]]
