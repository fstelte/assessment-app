---
feature: 20261222-082115-description-create-api
status: planned
created: 2026-12-22
chunk_size: adaptive
total_tasks: 11
estimated_lines: 1100
---

# Read-only Risk API (v1) Tasks

## Overview

This task list implements the read-only Risk API described in
[design.md](design.md). The API runs in its own opt-in `api` container,
built from the same image through `create_api_app()` and flask-smorest.
Clients use admin-issued opaque bearer tokens that always expire and carry
scopes (`risk:read`). The endpoints are `GET /api/v1/risks`,
`/risks/{id}`, `/risk-reference` and `/health`, plus Swagger UI. Every task
ships its own tests (constitution III).

## Task List

### Foundation

#### Task 1: Add the flask-smorest dependency and bump the version
- **Estimate:** ~20 lines (plus lock file churn)
- **Files:** `pyproject.toml`, `poetry.lock`, `uv.lock`
- **Description:** Add `flask-smorest`, which brings in marshmallow and
  apispec, and confirm it resolves against `flask>=3.1.3`. Bump
  `[tool.poetry] version` to `2026.12.4`. If flask-smorest conflicts, switch
  to APIFlask here and note the change in the design.
- **Depends on:** None
- **Acceptance:** Both lock files resolve. `python -c "import flask_smorest"`
  works, and the existing test suite still passes.
- **Evidence:** Lock commands succeed, plus `pytest -q` output.

#### Task 2: ApiToken model, scopes, config and migration
- **Estimate:** ~130 lines
- **Files:** `scaffold/apps/api/__init__.py`, `scaffold/apps/api/models.py`,
  `scaffold/models/__init__.py`, `scaffold/config.py` (incl.
  `API_AUTH_FAIL_RATE_LIMIT` and `API_DATABASE_URL`),
  `migrations/versions/<rev>_api_tokens.py`, `tests/test_api_tokens.py`
- **Description:**
  - `ApiToken` model as in the design's data model, with
    `API_SCOPES = {"risk:read": ...}`.
  - Classmethod `ApiToken.issue(name, scopes, lifetime, created_by)` returns
    `(token, raw)`. The raw token is `aat_` + `token_urlsafe(32)`, and only
    its SHA-256 and display prefix are stored. It rejects unknown scopes and
    lifetimes above the maximum.
  - `token.revoke(by_user)`, plus `is_active` and `has_scope()`.
  - Settings `API_TOKEN_MAX_LIFETIME_DAYS` (90), `API_RATE_LIMIT`
    (`120/minute`), `API_DOCS_ENABLED` (true), `API_AUTH_FAIL_RATE_LIMIT`
    (`20/minute`) and `API_DATABASE_URL` (optional, falls back to
    `DATABASE_URL`).
  - The issuing limit is enforced on the server side. A lifetime above the
    maximum is rejected, not only hidden in the UI (CHK018).
  - Import the model in `scaffold/models/__init__.py` so it is in the
    metadata.
  - Do **not** add `scaffold.apps.api` to `_DEFAULT_MODULES`, so `web` never
    serves the API blueprints.
- **Depends on:** Task 1
- **Acceptance:** The migration upgrades and downgrades cleanly. Issuing a
  token stores the hash, never the raw value. Expiry, revocation and scope
  checks behave as designed.
- **Evidence:** `pytest tests/test_api_tokens.py` passes, plus
  `flask db upgrade` and `flask db downgrade` output.

#### Task 3: The `require_api_token(scope)` decorator
- **Estimate:** ~90 lines
- **Files:** `scaffold/apps/api/auth.py`, `tests/test_api_auth.py`
- **Description:**
  - Parse `Authorization: Bearer …`, hash it and look it up.
  - Return 401 with `WWW-Authenticate: Bearer` for a missing, malformed,
    unknown, expired or revoked token. The body is **generic** and the
    specific reason goes only to the server log, without the raw token.
    Return 403 for a missing scope.
  - Set `g.api_token` and update `last_used_at`.
- **Depends on:** Task 2
- **Acceptance:** Each rejection path returns the right status and header,
  and a valid token passes with `g.api_token` set.
- **Evidence:** `pytest tests/test_api_auth.py` passes.

### Core Implementation

#### Task 4: The `create_api_app()` factory and health endpoint
- **Estimate:** ~110 lines
- **Estimate (revised):** ~140 lines
- **Files:** `scaffold/api_app.py`, `scaffold/__init__.py` (export
  `create_api_app`), `scaffold/apps/api/risk_v1.py` (blueprint skeleton),
  `tests/conftest.py` (api app/client fixture), `tests/test_api_app.py`
- **Description:**
  - Load `Settings`, init `db` and the limiter, configure the flask-smorest
    `Api` (OpenAPI 3, title and version, `bearerAuth` scheme,
    `/api/v1/openapi.json`, Swagger UI at `/api/v1/docs`, gated by
    `API_DOCS_ENABLED`).
  - JSON error handlers for 400, 401, 403, 404, 422, 429 and 500.
  - Unauthenticated `GET /api/v1/health` with a trivial DB check. When the
    database is down it returns 503 `{"status":"unavailable"}` with no
    internal detail.
  - Security headers on every response (nosniff, `no-store`, frame DENY,
    `no-referrer`, a strict CSP with a relaxed CSP only for `/docs`). No
    CORS headers. ProxyFix as in `web`. Uses `API_DATABASE_URL` when set
    (decision 20261222-0930).
  - No login manager, CSRF, session or UI blueprints.
- **Depends on:** Task 3
- **Acceptance:** The spec and docs are served, and nothing is served when
  docs are disabled. Health returns `{"status":"ok"}`. The URL map has no
  `/login`, `/admin` or UI routes. The security headers are present, an
  `Origin` request gets no `Access-Control-*` headers, and
  `API_DATABASE_URL` overrides `DATABASE_URL`.
- **Evidence:** `pytest tests/test_api_app.py` passes.

#### Task 5: Risk schemas, `GET /risks/{id}` and `GET /risk-reference`
- **Estimate:** ~140 lines
- **Files:** `scaffold/apps/api/schemas.py`, `scaffold/apps/api/risk_v1.py`,
  `tests/test_api_risk_v1.py`
- **Description:**
  - Marshmallow schemas documenting the `serialize_risk()` output (user ref
    `{id,name,email}`, component ref, control, ticket link, the impact and
    chance weight object) plus the reference and error schemas.
  - `GET /risks/{id}` uses `serialize_risk()` with the risk module's eager
    loads and returns 404 if the risk doesn't exist.
  - `GET /risk-reference` returns severity thresholds and enum values.
  - Both require `risk:read`.
- **Depends on:** Task 4
- **Acceptance:** The responses match `serialize_risk()`. Both endpoints
  appear in the OpenAPI spec with the security requirement, and requests
  without a token get 401.
- **Evidence:** `pytest tests/test_api_risk_v1.py` passes, and the spec
  contains both paths.

#### Task 6: The `GET /risks` list endpoint
- **Estimate:** ~90 lines
- **Files:** `scaffold/apps/api/risk_v1.py`, `scaffold/apps/api/schemas.py`,
  `tests/test_api_risk_v1.py`
- **Description:**
  - Pagination with `page` (default 1) and `page_size` (default 50, max 200),
    returning `X-Total-Count` and `Link` headers.
  - `status` filter (open|mitigated|closed|all, default all) following
    `is_closed` and `is_mitigated`.
  - `updated_since` (ISO-8601, UTC when no offset is given).
  - Ordered by `updated_at`, then `id`.
- **Depends on:** Task 5
- **Acceptance:** Paging is stable across pages. Each status value returns
  the right set, `updated_since` excludes older risks, and invalid parameters
  return 422.
- **Evidence:** `pytest tests/test_api_risk_v1.py` passes.

#### Task 7: Per-token rate limit and access log [P]
- **Estimate:** ~80 lines
- **Parallel:** Can run with Tasks 5 and 6
- **Files:** `scaffold/api_app.py`, `scaffold/apps/api/auth.py`,
  `tests/test_api_ratelimit.py`
- **Description:**
  - flask-limiter key function keyed on `g.api_token.id`, with
    `API_RATE_LIMIT` applied to the authenticated endpoints. 429 responses
    include `Retry-After`.
  - A per-IP limit on failed authentication with
    `API_AUTH_FAIL_RATE_LIMIT`, so repeated 401s from one IP lead to 429
    (CHK003).
  - An `after_request` hook writes a structured log line (token prefix,
    method, path, status, duration, and the reject reason on 401), and the
    raw token is never logged.
- **Depends on:** Task 4
- **Acceptance:** Going over the limit returns 429 for that token only.
  Repeated invalid tokens from one IP get 429 after the threshold. The log
  line holds no secret material.
- **Evidence:** `pytest tests/test_api_ratelimit.py` passes (memory storage
  in tests).

#### Task 8: Admin token UI [P]
- **Estimate:** ~170 lines
- **Parallel:** Can run with Tasks 3–7
- **Files:** `scaffold/apps/admin/routes.py`,
  `scaffold/apps/admin/templates/admin/api_tokens.html`,
  `scaffold/apps/admin/templates/admin/users.html` (link next to the SCIM
  tokens link), `scaffold/translations/en.json`,
  `scaffold/translations/nl.json`, `tests/test_admin_api_tokens.py`
- **Description:**
  - `GET /admin/api/tokens` lists tokens with name, prefix, scopes, creator,
    created, expires, last used and an active/expired/revoked status badge.
  - `POST /admin/api/tokens/create` takes a name, a lifetime preset
    (1h/1d/7d/30d/90d, filtered by the configured maximum) and scope
    checkboxes. The raw token is shown once.
  - `POST /admin/api/tokens/<id>/revoke`. Any admin can revoke any token.
    Tokens whose creator was deleted show "deleted user".
  - The create response is sent with `Cache-Control: no-store`.
  - Audit `details` contain name, prefix, scopes and expires_at, and never
    the raw token (CHK019).
  - Admin-only, with `require_fresh_login()`, and the audit events
    `api_token_created` and `api_token_revoked`.
  - Tailwind template that reuses the admin macros, plus a note that tokens
    expose risk data, including owner names and emails. All strings are
    localized in en and nl.
- **Depends on:** Task 2
- **Acceptance:** Non-admins get 403. The token appears only in the create
  response, and that response has `no-store`. Revoked tokens show as revoked, and the audit entries exist.
- **Evidence:** `pytest tests/test_admin_api_tokens.py` passes, plus a
  screenshot of the admin page in the dev app.

### Integration & Polish

#### Task 9: Compose service and nginx routing
- **Estimate:** ~70 lines
- **Files:** `docker/example.compose.prod.yml`,
  `docker/example.compose.prod.ghcr.yml`, `docker/example.compose.dev.yml`,
  `docker/nginx/nginx.conf`
- **Description:**
  - An `api` service with the same image as `web` and a **minimal
    `environment:` list** (database and Redis, `SECRET_KEY`, `API_*`
    including the optional `API_DATABASE_URL`, logging and ProxyFix; no
    `env_file: ../.env.production`). No published host port. The command is
    `gunicorn --no-control-socket --bind 0.0.0.0:8000
    "scaffold:create_api_app()"`. It also has `profiles: ["api"]`,
    `depends_on` postgres and redis, a healthcheck on `/api/v1/health`, and
    no migrations.
  - nginx `location /api/v1/` proxies to `api:8000` through the resolver and
    variable-upstream pattern, and returns a JSON 503 `API not enabled` when
    the upstream is missing.
- **Depends on:** Task 4
- **Acceptance:** `docker compose config` shows no SAML or backup keys in
  `api` and no host port. With `--profile api`, `curl /api/v1/health`
  through the gateway returns 200. Without the profile it returns the JSON 503, and the
  web UI keeps working either way.
- **Evidence:** dev compose `docker compose ... up` and the curl output for
  both cases.

#### Task 10: Restore revokes all API tokens
- **Estimate:** ~70 lines
- **Files:** `docker/restore/restore_db.py`,
  `scaffold/apps/admin/backup_utils.py`, `tests/test_restore_api_tokens.py`
  (or extend the existing restore tests)
- **Description:** Next to the session rotation, set `revoked_at = now()` on
  every active `api_tokens` row, in the raw-SQL standalone restore (SQLite
  and Postgres) and in the in-app restore. Skip quietly when the table
  doesn't exist yet (older backups). Report the count in the restore log and
  the restore state (decision 20261222-0930, CHK002).
- **Depends on:** Task 2
- **Parallel:** Can run with Tasks 3–9
- **Acceptance:** After either restore path no token is active, a backup
  without the table restores without error, and the count is logged.
- **Evidence:** The restore tests pass.

#### Task 11: Documentation and release notes
- **Estimate:** ~120 lines (docs)
- **Files:** `docs/deployment.md`, `docs/architecture.md`, `README.md`,
  `docker/README.md`, `env.production.example`,
  `ansible/roles/default_install/templates/env.j2` (comment only: not
  supported natively), `docs/history.md`,
  `specs/20261222-082115-description-create-api/release-notes.md`
- **Description:**
  - `docs/deployment.md`: enabling the `api` profile, the new env vars,
    issuing and revoking tokens, rotation advice for BI tools, a curl example
    and the Swagger UI location.
  - `docs/deployment.md` also covers: setting up a read-only Postgres role
    for `API_DATABASE_URL`, "API tokens after a restore" (all revoked, so
    reissue them), and that the API is Docker-only in v1.
  - `docs/architecture.md`: the `api` container and the second app factory.
  - `docker/README.md`: the `api` profile.
  - `env.production.example`: every new `API_*` variable.
  - `README.md`: a short feature mention.
  - `docs/history.md` row in the house format (**Behaviour change**,
    **Upgrade**: migration, new settings, opt-in profile) plus
    `release-notes.md`, both naming version `2026.12.4`.
- **Depends on:** Tasks 1–10
- **Acceptance:** The docs cover every new env var and the operator steps,
  and the version is named consistently.
- **Evidence:** The docs diff reviewed, and the env var names grep-match
  `scaffold/config.py`.

## Notes

- The `api` module is deliberately **not** in `_DEFAULT_MODULES`. Its
  blueprints only live in `create_api_app()`, and `web` only knows the
  `ApiToken` model (needed for migrations and the admin UI).
- The SCIM token flow (`admin/routes.py` `scim_token_create` and
  `scim_token_revoke`, and `scim/auth.py`) is the reference pattern for
  hashing, audit logging and the show-once UI.
- Analyze fixes (2026-12-22, decision 20261222-0930): security headers, no
  CORS, failed-auth limiter, generic 401, no-store token page, tokens as
  service credentials, restore revokes tokens (new Task 10), minimal api
  env and optional read-only DB URL, Docker-only in v1.
- Open design questions handled in tasks: flask-smorest compatibility (Task
  1), the nginx 503 when the profile is off (Task 9), naive `updated_since`
  values treated as UTC (Task 6).
- `last_used_at` is written on every request. Throttle it only if it shows
  up as a hotspot.
- Deferred and out of scope: write endpoints and scopes, BIA and CSA
  endpoints, top-level component and control collections, extra list filters
  (severity, component_id, treatment_owner_id), linked-entity sub-routes, and
  a badge for tokens expiring soon.
- After code changes, run `graphify update .`.

## Progress
- [ ] Task 1: Add the flask-smorest dependency and bump the version
- [x] Task 2: ApiToken model, scopes, config and migration (fcbc57b; 12 tests pass; migration up/down/up verified on SQLite from a stamped 20261217_0001 schema, Postgres pending Task 9)
- [x] Task 3: The `require_api_token(scope)` decorator (10 tests pass)
- [x] Task 4: The `create_api_app()` factory and health endpoint (10 tests pass)
- [x] Task 5: Risk schemas, `GET /risks/{id}` and `GET /risk-reference` (6 tests pass; also fixed create_api_app to import every apps/*/models so mappers configure)
- [x] Task 6: The `GET /risks` list endpoint (13 tests pass; query parameters are validated before the token, so bad parameters give 422 even without a token)
- [x] Task 7: Per-token rate limit and access log (4 tests pass; limits checked inside require_api_token with the limiter's storage instead of a key function, because flask-limiter decorators run before the token is known; Task 11 must document PROXY_FIX_ENABLED for the api service)
- [x] Task 8: Admin token UI (9 tests pass; screenshot evidence pending a dev-app run, see Task 9)
- [ ] Task 9: Compose service and nginx routing (config committed; curl verification with and without the api profile pending: Docker was not running. Task 11 must document --env-file for the api profile, FIELD_ENCRYPTION_KEYS for the api service, and assessment_app-api-1 in RESTORE_STOP_CONTAINERS)
- [x] Task 10: Restore revokes all API tokens
- [x] Task 11: Documentation and release notes
