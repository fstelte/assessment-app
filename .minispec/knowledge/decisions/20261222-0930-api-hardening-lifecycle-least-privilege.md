---
type: decision
id: 20261222-0930-api-hardening-lifecycle-least-privilege
date: 2026-12-22
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/api_app.py
  - scaffold/apps/api/auth.py
  - scaffold/apps/admin/routes.py
  - scaffold/apps/admin/backup_utils.py
  - docker/restore/restore_db.py
  - docker/example.compose.prod.yml
  - docker/example.compose.prod.ghcr.yml
  - docker/example.compose.dev.yml
  - scaffold/config.py
  - docs/deployment.md
tags: [api, security, restore, tokens, least-privilege]
participants: [Ferry Stelte, Claude]
---

# API hardening, token lifecycle on restore, and least privilege for the api container

## Context

`/minispec.analyze` and the security checklist (CHK001–006, CHK014–015)
found that the new API app skips the web app's Talisman setup, so its HTTP
hardening, CORS policy and unauthenticated rate limit were undefined. Token
behaviour on creator changes and on database restore was also undefined
(decision 20261107-0855 ends all sessions on restore). The `api` container
would have received every secret and the read-write database credentials.
Constitution II requires secure defaults.

## Decision

**HTTP hardening (API app)**
- Every response sets `X-Content-Type-Options: nosniff`,
  `Cache-Control: no-store`, `X-Frame-Options: DENY` and
  `Referrer-Policy: no-referrer`. HSTS stays at the gateway.
- A strict CSP applies to everything except `/api/v1/docs`. The docs get a
  CSP that allows only the Swagger UI assets they need, served locally where
  possible.
- No CORS headers are sent, so cross-origin browser calls are denied by
  default. An allow-list is follow-up work if a browser client ever needs
  one.
- Failed authentication (401) is rate-limited per client IP with
  `API_AUTH_FAIL_RATE_LIMIT` (default `20/minute`), separately from the
  per-token limit, and answered with 429.
- The 401 body is generic (`invalid or missing token`) and doesn't say
  whether the token was unknown, expired or revoked. The reason goes only
  into the server log, together with the token prefix if one is available.
- ProxyFix is configured as in `web`, so logs and the per-IP limit see the
  real client.

**Admin token page**
- The create response (which shows the raw token once) is sent with
  `Cache-Control: no-store`.

**Token lifecycle**
- Tokens are organisation service credentials. They stay valid when their
  creating admin is demoted, deactivated or deleted, and `created_by` then
  shows as a deleted user. Admins see every token and can revoke any token.
- A database restore revokes all API tokens, in both
  `docker/restore/restore_db.py` (raw SQL next to the session rotation) and
  the in-app restore in `backup_utils.py`. Each run sets `revoked_at` on
  every active token, skips quietly when the table doesn't exist yet, and
  reports how many tokens were revoked. Operators reissue tokens after a
  restore.

**Least privilege (api container)**
- The `api` compose service gets a minimal environment: the database and
  Redis connection settings, `SECRET_KEY` (needed by the Flask config),
  `API_*` settings and logging and ProxyFix settings. It does not get
  `env_file: ../.env.production` as a whole, so no SAML keys, backup
  encryption key or mail credentials.
- An optional `API_DATABASE_URL` lets operators point the API at a read-only
  Postgres role. When it isn't set, `DATABASE_URL` is used. The read-only
  role setup is documented in `docs/deployment.md`.

**Ansible native install**
- v1 of the API needs the Docker deployment. A systemd unit for native
  installs is follow-up work, and the docs and history say so.

## Consequences

### Positive
- ✅ The new HTTP surface is as hardened as the web app.
- ✅ A restore can't bring back a token that was revoked after the backup was
  taken.
- ✅ A compromised API container exposes far fewer secrets, and can be made
  read-only at database level.

### Negative
- ⚠️ After a restore, every integration needs a new token.
- ⚠️ The compose `api` service duplicates a list of environment variables
  instead of reusing the env file, so it can drift when settings are added.
- ⚠️ A token can outlive the admin who issued it, so admins have to review
  the token list.
