---
type: checklist
domain: security
feature: 20261222-082115-description-create-api
created: 2026-12-22
status: active
---

# Security Requirements Quality Checklist

**Purpose:** Check that the security requirements for the read-only Risk API
are complete, clear and consistent before implementation starts.
**Feature:** 20261222-082115-description-create-api
**Sources:** design.md, tasks.md, decisions 20261222-0830, -0840, -0850 and
-0900, constitution principle II.

## Completeness

- [x] CHK001 - Does the design say what happens to a user's tokens when that
  admin is deactivated, deleted or loses the admin role? [Gap, Data Model
  `created_by_id` ON DELETE SET NULL]
- [x] CHK002 - Does the design say whether a database restore revokes or
  keeps API tokens, consistent with "restore invalidates all sessions"?
  [Gap, Decision 20261107-0855]
- [x] CHK003 - Is there a rate limit or lockout for **unauthenticated** or
  invalid-token requests (token guessing, 401 floods)? The per-token limit
  only covers valid tokens. [Gap, Decision -0900]
- [x] CHK004 - Does the design define the CORS policy for `/api/v1`
  (deny by default, or allow-list origins)? [Gap, Design §create_api_app]
- [x] CHK005 - Are security response headers (HSTS, `X-Content-Type-Options`,
  `Cache-Control: no-store`, a CSP for Swagger UI) specified for the API app,
  given that it skips the web app's Talisman setup? [Gap, Design
  §create_api_app]
- [x] CHK006 - Does the design require `Cache-Control: no-store` (or an
  equivalent) on the admin page that shows the raw token once? [Gap, Design
  §Admin token management]
- [x] CHK007 - Is it stated that failed authentication attempts (401 and 403)
  are logged, and which fields are logged? [Gap, Decision -0900]
- [ ] CHK008 - Is a retention or cleanup rule defined for expired and revoked
  token rows? [Gap, Data Model]

## Clarity

- [x] CHK009 - Is the 401 response body defined so that it doesn't reveal
  *why* a token was rejected (unknown, expired or revoked)? [Clarity, Design
  §Errors]
- [x] CHK010 - Is it explicit whether any admin can revoke any token, or only
  the token's creator? [Clarity, Design §Admin token management]
- [x] CHK011 - Is "the raw token is never logged" stated for every logging
  surface (access log, audit `details`, error handlers, gunicorn logs)?
  [Clarity, Data Model, Task 7]
- [x] CHK012 - Is the health check's response defined for when the database
  is unreachable, without leaking internal detail (DSN, stack trace)?
  [Clarity, Design §API/Interface `/health`]
- [ ] CHK013 - Is `API_DOCS_ENABLED=true` by default justified against the
  constitution's "secure defaults", or should production default to off?
  [Clarity, Design §Configuration, Constitution II]

## Consistency

- [x] CHK014 - Is "read-only" enforced consistently at every layer? The
  design enforces it only at application level, while the `api` container
  uses the same read-write database credentials as `web`. Should there be a
  read-only database role, or is the residual risk accepted? [Consistency,
  Decision -0830]
- [x] CHK015 - Does the `api` container getting the full `.env.production`
  (SECRET_KEY, SAML keys, BACKUP_ENCRYPTION_KEY) match least privilege, or
  should the design list the minimal env set? [Consistency, Design
  §Deployment]
- [x] CHK016 - Is it specified that the `api` service publishes no host port
  and is reachable only through the gateway, consistent with "TLS via the
  existing gateway"? [Consistency, Decision -0900]
- [x] CHK017 - Are the rate-limit key (token id) and the ProxyFix/real-IP
  settings consistent for the API app, so that rate limits and logs show
  real clients and not the gateway? [Consistency, Task 7]

## Measurability

- [x] CHK018 - Are the lifetime limits measurable from end to end? Is
  issuing a token with a lifetime above `API_TOKEN_MAX_LIFETIME_DAYS`
  rejected on the server side, not only hidden in the UI? [Measurability,
  Decision -0840]
- [x] CHK019 - Are the audit events (`api_token_created`,
  `api_token_revoked`) specified with their exact `details` fields (name,
  scopes, expires_at, prefix), so their presence can be verified?
  [Measurability, Design §Admin token management]
- [x] CHK020 - Is the token entropy and format (`aat_` + 32 bytes urlsafe)
  stated precisely enough to test, and is the stored display prefix short
  enough that it doesn't weaken the secret? [Measurability, Data Model]

## Coverage

- [x] CHK021 - Are the affected roles and data classes for "who can now read
  what" listed in full, including closed risks, approval comments and
  owner/approver emails? [Coverage, Constitution II, Decision -0850]
- [ ] CHK022 - Does the design address whether any risk data should be
  hidden from token holders (for example sensitive risk descriptions), or
  explicitly confirm that every risk is visible with `risk:read`? [Coverage,
  Design §Risk payload]
- [ ] CHK023 - Is a limit on the number of active tokens (globally or per
  name) defined or explicitly waived? [Coverage, Data Model]
- [ ] CHK024 - Is the rotation flow for BI tokens defined (issue a new token
  while the old one is still valid, then revoke the old one), so that
  rotation doesn't force downtime or overly long lifetimes? [Coverage,
  Decision -0840 consequences]

## Summary

- **Total items:** 24
- **Focus areas:** token lifecycle (CHK001, 002, 008, 010, 018, 023, 024),
  transport and HTTP hardening (CHK004, 005, 006, 016, 017), logging and
  audit (CHK007, 011, 019), least privilege (CHK014, 015, 021, 022),
  information disclosure (CHK009, 012, 013).
- **Key gaps identified:**
  1. No limit on invalid-token or unauthenticated requests (CHK003).
  2. Read-only is enforced only in code. The API container has read-write
     database credentials and the full secret set (CHK014, CHK015).
  3. Tokens survive when their creator is demoted or deleted, and when the
     database is restored (CHK001, CHK002).
  4. CORS and security headers are undefined for the new app, because it
     skips Talisman (CHK004, CHK005).

## Resolutions (2026-12-22, /minispec.analyze)

Resolved by decision 20261222-0930-api-hardening-lifecycle-least-privilege
and the updated design and tasks:
- CHK001: tokens are service credentials and survive changes to their
  creator. CHK002: a restore revokes all tokens (Task 10).
- CHK003: per-IP limit on failed authentication. CHK004: no CORS headers.
  CHK005: security headers and CSP (Task 4). CHK006: `no-store` on the token
  page (Task 8).
- CHK007, CHK009, CHK011: generic 401 body, with the reason and token prefix
  logged on the server and never the raw token (Tasks 3 and 7).
- CHK010: any admin can revoke any token. CHK012: health returns 503
  `unavailable` with no detail.
- CHK014: optional read-only `API_DATABASE_URL`. CHK015: minimal api
  environment. CHK016: no host port. CHK017: ProxyFix as in `web`.
- CHK018: server-side lifetime cap (Task 2). CHK019: audit `details` fields
  listed (Task 8). CHK020: format `aat_` + `token_urlsafe(32)`, prefix for
  display only (decision -0840). CHK021: roles and data listed (decision
  -0850, design Constitution Check).

Still open (non-blocking, to settle during implementation or follow-up):
- CHK008: retention of expired and revoked rows. Keep them for audit for now.
- CHK013: `API_DOCS_ENABLED` default. True is accepted, because the whole
  service is opt-in.
- CHK022: every risk is visible with `risk:read`. Confirm this in the docs.
- CHK023: no limit on the number of active tokens (waived for v1).
- CHK024: rotation advice goes in `docs/deployment.md` (Task 11): issue a new
  token, switch over, then revoke the old one.
