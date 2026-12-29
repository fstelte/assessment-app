---
type: decision
id: 20261226-2335-tools-export-server-renders-from-answers
date: 2026-12-26
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/tools/
  - tests/test_tools_export.py
tags: [security, tools, pdf]
participants: [Ferry Stelte, Claude]
---

# The server makes the tool results from the answers

## Context

The browser worked out the results of Cloud Sovereignty and the AI Act checker and sent the finished HTML to the PDF route. That is untrusted HTML, and there was no template a house style could use.

## Options Considered

- **A: The browser sends the answers; the server works out the results and makes the HTML (chosen).**
- B: Keep the HTML of the browser and only put a page frame around it. Rejected: untrusted HTML stays, and a house style only works partly.

## Decision

- Questions, scoring and texts are in Python, for the page, the results and the PDF.
- Every value is checked against what the questionnaire can send. Any other field, `html` included, is refused with 400.
- The server draws the radar chart as SVG.

## Consequences

### Positive
- ✅ No route renders HTML from a browser.
- ✅ Screen and PDF cannot differ, and both tools have a print template.
- ✅ The page no longer loads a script from a CDN.

### Negative
- ⚠️ The results need a request; the page does not work offline any more.

## Related Decisions

- [[20261226-2330-tools-export-login-by-default]]
- [[20261226-2310-pdf-two-layouts-screen-and-print]]
