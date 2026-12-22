---
feature: 20261222-082115-description-create-api
status: planned
created: 2026-12-22
decisions:
  - 20261222-0830-public-api-separate-flask-factory
  - 20261222-0840-api-opaque-tokens-with-expiry-and-scopes
  - 20261222-0850-api-v1-risk-resource-shape
  - 20261222-0900-api-deployment-gateway-profile-ratelimit
  - 20261222-0930-api-hardening-lifecycle-least-privilege
---

# Read-only Risk API (v1) Design

## Overview

A separate `api` container serves a read-only, OpenAPI/Swagger-documented REST
API at `/api/v1`, exposing risk workspace data. It runs from the same Docker
image and Flask codebase as `web`, through a dedicated app factory
(`create_api_app()`) that registers only API blueprints. Clients authenticate
with opaque bearer tokens. Only admins can issue tokens, in the existing web
admin area. Every token has a required expiry (up to 90 days, configurable)
and an explicit scope list. v1 offers only `risk:read`. The service is opt-in
per deployment (compose profile `api`), and the existing nginx gateway routes
it by path.

## User Stories

- As an **admin**, I want to create an API token with a name, a lifetime and
  the `risk:read` scope, so that I can give a BI tool or script controlled
  access to risk data.
- As an **admin**, I want to see every API token with its prefix, creator,
  scopes, expiry and last use, and revoke any token immediately, so that I
  stay in control of external access.
- As a **BI tool or script**, I want to page through all risks and fetch only
  those changed since my last run (`updated_since`), so that I can keep a
  report or external system in sync efficiently.
- As an **integration developer**, I want an OpenAPI spec and Swagger UI where
  I can authorize with my token and try the endpoints, so that I can build
  against the API without reading source code.
- As an **operator**, I want the API to be an opt-in container behind the
  existing gateway, with a healthcheck and rate limits, so that enabling it is
  a deliberate, low-risk change.

## Components

### `scaffold/apps/api/` (new module)
Owns the public API (constitution principle I). It contains:
- `models.py`: the `ApiToken` model.
- `auth.py`: the `require_api_token(scope)` decorator. It parses
  `Authorization: Bearer aat_…`, hashes the token (SHA-256), looks it up and
  rejects it with **401** if it is missing, unknown, expired or revoked, or
  with **403** if the required scope is absent. It sets `g.api_token`,
  updates `last_used_at` and writes a structured access log line (token
  prefix, method, path, status).
- `schemas.py`: marshmallow schemas for the risk, user ref, component ref,
  control ref, ticket link, risk reference and error payloads. They document
  the existing `serialize_risk()` output, and `serialize_risk()` remains the
  source of the data.
- `risk_v1.py`: a flask-smorest `Blueprint` with the GET endpoints below. It
  imports from `scaffold.apps.risk.models` and `scaffold.apps.risk.services`
  (cross-domain use documented here: the API is a read-only facade over the
  risk module's own abstractions).
- Token lifecycle lives as methods on the model:
  `ApiToken.issue(name, scopes, lifetime, created_by)` returns
  `(token, raw_token)`, and `token.revoke(by_user)`. The admin routes use
  both. There is no separate service module.

### `create_api_app()` (in `scaffold/__init__.py` or `scaffold/api_app.py`)
- Loads `Settings`, initializes `db` and the limiter, and registers the
  flask-smorest `Api` with only the `api` blueprints.
- It has no Flask-Login, CSRF, session or template setup, and no UI blueprints.
- JSON error handlers return `{"code", "status", "message"}` for 400, 401,
  403, 404, 429 and 500. The 401 message is generic.
- Security headers on every response: `nosniff`, `Cache-Control: no-store`,
  `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and a strict CSP
  (with a relaxed one only for `/api/v1/docs`). No CORS headers are sent.
  ProxyFix is configured as in `web`. See decision 20261222-0930.
- Failed authentication is rate-limited per IP (`API_AUTH_FAIL_RATE_LIMIT`).
- Uses `API_DATABASE_URL` when set (an optional read-only role), and
  otherwise `DATABASE_URL`.
- OpenAPI 3 config: title "Assessment App API", version `v1`, `bearerAuth`
  security scheme (HTTP bearer), spec at `/api/v1/openapi.json`, Swagger UI at
  `/api/v1/docs`.

### Admin token management (existing `admin` blueprint, web container)
- `GET /admin/api/tokens` lists tokens with name, prefix, scopes, creator,
  created, expires, last used and status (active, expired or revoked).
- `POST /admin/api/tokens/create` takes the form fields name, lifetime preset
  (1h/1d/7d/30d/90d, filtered by the configured maximum) and scope checkboxes
  (only `risk:read`). The raw token is shown **once** on the result page, with
  a copy button.
- `POST /admin/api/tokens/<id>/revoke`.
- The create response is sent with `Cache-Control: no-store`. Admins see
  and can revoke every token, including tokens whose creator has been
  deleted or demoted (tokens are service credentials).
- All of these are admin-only and use `require_fresh_login()`. Create and
  revoke write audit log entries (`api_token_created`, `api_token_revoked`),
  following the SCIM token pattern.
- Tailwind UI built on existing admin macros, with all copy localized (en and
  nl). The page notes that tokens grant read access to risk data, including
  owner names and emails.

### Deployment
- Compose service `api` in the prod, ghcr and dev examples. It uses the same
  image as `web`, with a **minimal environment** (database and Redis,
  `SECRET_KEY`, `API_*`, logging and ProxyFix, and no whole
  `.env.production`), no published host port, and
  `command: gunicorn --no-control-socket --bind 0.0.0.0:8000 "scaffold:create_api_app()"`,
  `profiles: ["api"]`, `depends_on: postgres, redis`, and a healthcheck on
  `/api/v1/health`. It does not run migrations, because `web` owns the
  release flow.
- nginx: `location /api/v1/` proxies to `api:8000` through the existing
  resolver and variable-upstream pattern. If the upstream can't be resolved
  or reached, nginx returns a JSON 503 (`API not enabled`), not the
  maintenance page.
- **Restore:** both restore paths (`docker/restore/restore_db.py` and the
  in-app restore in `backup_utils.py`) revoke all active API tokens, next to
  the existing session rotation.
- **Ansible native (systemd) installs are not supported in v1.** The API
  needs the Docker deployment.
- `docs/deployment.md` and `README.md` gain a section on enabling the profile,
  the new env vars, issuing tokens and an example `curl` call.

## Data Model

### `api_tokens` (new table, Alembic migration)

| Column        | Type                     | Notes |
|---------------|--------------------------|-------|
| id            | Integer PK               | |
| name          | String(120), not null    | Human label, e.g. "Power BI – risk dashboard" |
| token_prefix  | String(16), not null     | First characters of the raw token (e.g. `aat_Ab12Cd`), for display only |
| token_hash    | String(64), unique, not null, indexed | SHA-256 hex of the full raw token |
| scopes        | JSON (list of str), not null | v1: `["risk:read"]` |
| created_by_id | FK users.id, ON DELETE SET NULL | Admin who issued it |
| created_at    | DateTime tz, not null    | |
| expires_at    | DateTime tz, not null    | Required, capped at the configured maximum |
| last_used_at  | DateTime tz, null        | |
| revoked_at    | DateTime tz, null        | Revoked when set |
| revoked_by_id | FK users.id, ON DELETE SET NULL, null | |

- The raw token is `aat_` + `secrets.token_urlsafe(32)`. It is never stored or
  logged.
- A token is active when `revoked_at IS NULL AND expires_at > now()`.
- Known scopes are defined in code (`API_SCOPES = {"risk:read": "Read risk
  workspace items"}`), and unknown scopes are rejected when a token is issued.

### Configuration (`scaffold.config.Settings`)

| Env var | Default | Purpose |
|---------|---------|---------|
| `API_TOKEN_MAX_LIFETIME_DAYS` | `90` | Upper limit for token lifetime, and which presets are offered |
| `API_RATE_LIMIT` | `120/minute` | flask-limiter limit per token (Redis storage) |
| `API_DOCS_ENABLED` | `true` | Serve Swagger UI and openapi.json (can be turned off in hardened setups) |
| `API_AUTH_FAIL_RATE_LIMIT` | `20/minute` | Limit per client IP on failed authentication (401) |
| `API_DATABASE_URL` | *(unset → `DATABASE_URL`)* | Optional database URL for the API, e.g. a read-only Postgres role |

## API/Interface

Base path `/api/v1`. Every endpoint is GET. Every endpoint except health and
docs requires `Authorization: Bearer <token>` with scope `risk:read`.

| Method & path | Description |
|---------------|-------------|
| `GET /api/v1/risks` | Paginated list. Query: `page` (default 1), `page_size` (default 50, max 200), `status` = `open` \| `mitigated` \| `closed` \| `all` (default `all`), `updated_since` (ISO-8601 datetime, compared with `updated_at`). Ordered by `updated_at` ascending, then `id`, which keeps incremental pulls stable. Headers: `X-Total-Count`, `Link` (and flask-smorest's `X-Pagination`). |
| `GET /api/v1/risks/{id}` | A single risk. 404 if it doesn't exist. |
| `GET /api/v1/risk-reference` | `{severity_thresholds: [...], impact: [{value, weight}], chance: [...], treatment: [...], approval_status: [...], impact_areas: [...]}` |
| `GET /api/v1/health` | Unauthenticated. `{"status": "ok"}` after a trivial DB check. |
| `GET /api/v1/openapi.json`, `GET /api/v1/docs` | OpenAPI 3 spec and Swagger UI ("Authorize" accepts the bearer token). |

**Risk payload:** the existing `serialize_risk()` shape. It includes title,
description, impact and chance (value and weight), score, severity, the
residual fields, actual score and severity, the treatment fields,
`treatment_owner` and `approval_decided_by` as `{id, name, email}`, the
approval fields, embedded `components` (`{id, name, context}`), `controls`,
`impact_areas`, `ticket_links`, and `closed_at`, `created_at` and
`updated_at`. The deprecated aliases (`ticket_url`, `control`) stay for parity
with the in-app API.

**Status semantics:** `open` means not closed and not mitigated, `mitigated`
means mitigated and not closed, `closed` means closed. These match
`Risk.is_closed` and `Risk.is_mitigated`.

**Errors:** 401 (missing, invalid, expired or revoked token; generic
message; includes a
`WWW-Authenticate: Bearer` header), 403 (missing scope), 404, 422 (invalid
query parameters, flask-smorest default), 429 (rate limited, with
`Retry-After`).

**Not exposed:** any write methods, top-level components and controls, and
other domains. The legacy in-app `/api/risks` blueprint in `web` is unchanged.

## Constitution Check

- **Module ownership:** a new `api` module owns the API and token model. Risk
  data is accessed only through `risk.models` and `risk.services`. Token admin
  UI lives in the `admin` blueprint, beside the SCIM tokens.
- **Security and audit:** only admins can issue or revoke tokens, with fresh
  login required and audit entries. Tokens are hashed, always expire and carry
  scopes. The service is off by default (opt-in profile), with per-token rate
  limits. Affected data: risk data, including owner and approver names and
  emails, becomes readable by token holders.
- **Tests:** token issue, hash, expiry, revocation and scope checks; each
  endpoint (pagination, `status`, `updated_since`, 404); error codes;
  admin-only access to the token UI; a check that `create_api_app()` has no
  UI routes; a smoke test that the OpenAPI spec is generated.
- **Migration:** one Alembic migration for `api_tokens`.
- **Localization:** admin token UI strings in en and nl. API responses are not
  localized (machine-facing, English).
- **Operations:** compose service and profile, nginx location, new env vars
  and healthcheck, documented in `docs/deployment.md` and `README.md`.
- **Version:** bump `pyproject.toml` to `2026.12.4` and record it in
  `docs/history.md` and the release notes.

## Open Questions

- **flask-smorest and Flask version compatibility.** Check this against the
  pinned Flask version during implementation. Fall back to APIFlask if it
  conflicts.
- **nginx behaviour when the profile is off.** The exact config for returning
  a JSON 503 when `api` doesn't resolve (resolver failure versus
  `proxy_intercept_errors`) needs testing in the dev compose.
- **`last_used_at` write frequency.** Writing on every request is simple. If
  it becomes a hotspot under BI load, throttle it to at most once a minute
  per token.
- **Timezone handling for `updated_since`.** Requests without a timezone
  offset are treated as UTC. Document this in the OpenAPI description.
- **Token expiry warning.** We could show tokens expiring within 7 days in
  the admin list (a highlighted badge). This is a candidate nice-to-have
  rather than a requirement.
