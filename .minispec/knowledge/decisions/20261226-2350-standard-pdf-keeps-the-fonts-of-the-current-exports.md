---
type: decision
id: 20261226-2350-standard-pdf-keeps-the-fonts-of-the-current-exports
date: 2026-12-26
status: accepted
supersedes: null
superseded_by: null
impacts:
  - docker/fontconfig-local.conf
  - docker/Dockerfile
tags: [pdf, fonts]
participants: [Ferry Stelte, Claude]
---

# The standard PDFs keep the fonts they have now

## Context

The Kola rebrand added Inter and Space Grotesk to the pages. The PDFs never used them: the stylesheet is inside the document and its relative font addresses cannot be loaded. They use the default fonts of the Debian image.

## Options Considered

- **A: Keep the current fonts (chosen).**
- B: Embed the Kola fonts. Rejected: changes the look and the line breaks of every PDF.

## Decision

- The Alpine image installs the same fonts, and `docker/fontconfig-local.conf` makes the same choices.

## Consequences

### Positive
- ✅ Texts break at the same places as before.

### Negative
- ⚠️ PDFs and pages have different fonts.
- ⚠️ The font packages take up a large part of the image.

## Related Decisions

- [[20261226-2310-pdf-two-layouts-screen-and-print]]
