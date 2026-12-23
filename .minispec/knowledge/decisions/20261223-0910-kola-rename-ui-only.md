---
type: decision
id: 20261223-0910-kola-rename-ui-only
date: 2026-12-23
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/translations/en.json
  - scaffold/translations/nl.json
  - scaffold/templates/base.html
  - scaffold/templates/partials/navigation.html
tags: [branding, kola, i18n]
participants: [Ferry Stelte, Claude]
---

# The rename to Kola covers the web UI only

## Context

The product is now called Kola. Old names appear in several places:
"Assessment Platform" (`app.title`, `app.navigation.brand` in en/nl
translations), "Scaffold Platform" (default MFA issuer / WebAuthn RP name),
"Assessment App API" (API title), "Assessment App" (`.env.example`), plus
internal names (`scaffold` package, `scaffold-app` in pyproject, Docker names).

## Options Considered

- A: All user-facing names, including MFA issuer, API title, README and env examples.
- **B: Only what the web UI shows (chosen).**
- C: Everything, internals included. Rejected: breaks deployments and paths.

## Decision

- Browser title, nav brand and every UI translation string that names the
  product read "Kola" (en and nl).
- MFA issuer and WebAuthn defaults, the API title, README, env examples and all
  internal names stay as they are.

## Consequences

### Positive
- ✅ No effect on authenticator labels, API clients, deployments or docs.
- ✅ Small, contained change.

### Negative
- ⚠️ Authenticator apps and the API docs still show the old names until a later change.

## Related Decisions

- [[20261223-0900-kola-remap-palettes-not-templates]]
