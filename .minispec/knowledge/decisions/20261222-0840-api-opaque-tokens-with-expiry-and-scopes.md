---
type: decision
id: 20261222-0840-api-opaque-tokens-with-expiry-and-scopes
date: 2026-12-22
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/api/models.py
  - scaffold/apps/api/auth.py
  - scaffold/apps/admin/routes.py
  - scaffold/config.py
  - migrations/
tags: [api, authentication, tokens, security]
participants: [Ferry Stelte, Claude]
---

# API access uses admin-issued opaque bearer tokens with a required expiry and scopes

## Context

API access should use preferably short-lived tokens that only admins can
create. Consumers include scheduled BI tools, automation scripts, other
internal apps and people using Swagger UI. Write access is expected in a later
version. SCIM already has hashed, admin-created bearer tokens that never
expire.

## Options Considered

- A: OAuth2 client credentials (a long-lived client secret exchanged for
  15-minute JWTs). Most "short-lived", but adds a second concept and a token
  endpoint.
- **B: Opaque tokens with a required expiry (chosen).** Simplest to build, close
  to the existing SCIM pattern, and revocation is immediate because every
  request checks the database.
- C: Admin-minted short-lived JWTs only. This breaks scheduled consumers.

## Decision

- A new `ApiToken` model in the new `api` module. `SCIMToken` is not reused,
  because SCIM has different semantics.
- The raw token is generated with `secrets.token_urlsafe` and given a
  recognisable prefix (`aat_`). It is shown once. Only its SHA-256 hash is
  stored, plus a short display prefix so admins can identify it.
- Every token has an `expires_at`. The admin picks a preset: 1h, 1d, 7d, 30d
  or 90d. `API_TOKEN_MAX_LIFETIME_DAYS` (default 90) is the upper limit, and
  presets above it are hidden or rejected.
- Every token carries a list of scopes. v1 offers only `risk:read`, and each
  endpoint declares the scope it requires. Future write scopes never widen
  existing tokens.
- Each request looks up the hash. A token that is expired, revoked or missing
  the required scope is rejected (401 or 403). `last_used_at` is updated.
- Only admins create and revoke tokens, in the web app's admin area, with
  fresh login required and an audit log entry. The API container has no
  token-management endpoints.

## Consequences

### Positive
- ✅ Every token expires, and admins see the expiry date and last use.
- ✅ Revocation is immediate.
- ✅ Adding write scopes later is safe and needs no migration of existing tokens.

### Negative
- ⚠️ A leaked token stays valid until it expires or is revoked (up to 90 days
  by default).
- ⚠️ BI tokens have to be rotated by hand before they expire.
- ⚠️ One database lookup per request (by indexed hash, so it is cheap).
