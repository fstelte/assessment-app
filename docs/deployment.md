# Deployment Guide

This guide outlines deployment options for the scaffold application, focusing on the PostgreSQL backend.

## Containerised Deployment (Docker Compose)

1. Build image: `docker build -t scaffold-app -f docker/Dockerfile .`
2. Configure environment variables in `docker/.env` (copy from `.env.example`).
3. Start services: `docker compose up -d`.
4. Run migrations: `docker compose exec web flask db upgrade`.

The reference Compose file runs the web application alongside PostgreSQL.

The image has no Poetry. Leave out `poetry run` in commands inside a container.

### The app user and mounted folders

Since 2026.12.5 the `web`, `worker` and `api` containers run as the user `app` (uid and gid
10001) instead of root. The mounted folders have to belong to that user. **When you upgrade
from 2026.12.4 or older, change the owner once**, before you start the new version:

```bash
docker compose --env-file .env.production -f docker/compose.prod.yml run --rm --user 0 web \
  chown -R 10001:10001 /app/instance /backups /restore /maintenance
```

- If you skip this, the `web` container stops at start. Its log names the folders and the
  command. Nothing has been changed at that point.
- If you mount a folder for the audit log (`AUDIT_LOG_PATH`), add it to the command.
- The `db-backup` and `db-restore` containers still run as root and can use the folders
  whoever owns them. So can version 2026.12.4, if you have to go back.
- On Kubernetes: `runAsUser: 10001`, `runAsGroup: 10001` and `fsGroup: 10001`.

### PDF exports

The app makes PDFs with WeasyPrint. There is no browser in the image. By default the PDFs
look like the page on screen. For a house style with your own stylesheet, page frame and
fonts, see [pdf_export.md](pdf_export.md). For a tool PDF
([Cloud Sovereignty and AI Act](pdf_export.md#the-pdf-of-the-tools)) a visitor has to sign in,
unless you set `TOOLS_PDF_EXPORT_REQUIRE_LOGIN=false`.

A native installation needs the Pango library and fonts. The Ansible role installs them. By
hand on Debian or Ubuntu: `apt-get install libpango-1.0-0 libpangoft2-1.0-0
libharfbuzz-subset0 fontconfig fonts-wqy-zenhei fonts-liberation`.

### Maintenance Gateway & Fallback Page

- The production compose file now includes an Nginx `gateway` service listening on port 8000. It proxies requests to the Flask `web` container and serves the generated maintenance page whenever the upstream is unavailable (container starting, restarting, or database temporarily offline).
- Customise the message/branding by editing `docker/templates/maintenance.html.tmpl`; the rendered output is shared by Flask (for 503 responses) and Nginx (for upstream failures).
- Because the `web` container no longer exposes a host port, target `http://localhost:8000` via the `gateway` service. Continue using `docker compose exec web ...` for CLI tasks.
- Configure contact information via `.env.production` using `MAINTENANCE_CONTACT_EMAIL` (with optional `MAINTENANCE_CONTACT_LABEL` and `MAINTENANCE_CONTACT_LINK`). The entrypoint renders the HTML before database checks, keeping the page available even if the app fails to boot.
- Decide how Nginx integrates into your network perimeter:
  - If a platform load balancer already terminates TLS, keep the gateway internal-only and follow `docker/nginx/nginx.conf.example.behind-proxy.md`.
  - If the compose stack must face the public internet, pair it with the Certbot/security overlays and use `docker/nginx/nginx.conf.example.public.md` as the reference configuration.
- **Upload size limit.** The gateway sets `client_max_body_size 100m;` in the `http` block, so it applies to every server block, including the Certbot TLS listener. The SSP architecture overview accepts several files in one upload: up to 10 MB per file and up to 100 MB per batch. The page blocks a selection over 100 MB (decimal, which leaves room for multipart overhead) with a clear message before it is sent. Without this directive nginx falls back to its 1 MB default and rejects larger uploads with a bare `413 Request Entity Too Large` before the app can show a message. If you maintain your own gateway config, add the same line. An upstream load balancer or reverse proxy in front of the gateway needs a limit of at least 100 MB as well; with a lower limit, batches above it fail with that proxy's 413. Flask's `MAX_CONTENT_LENGTH` is deliberately left unset so the admin backup-restore upload is not capped. After changing the config, redeploy the `gateway` container (`docker compose up -d gateway`).

### Residual Repair After an Upgrade

`flask recalculate-residuals` corrects residual risks that no longer match the control self-assessments. The container entrypoint runs it at every start, after `flask db upgrade`, and the Ansible `default_install` role runs it after the migrations. If you run migrations by hand outside the container, run it yourself afterwards:

```bash
poetry run flask --app scaffold:create_app recalculate-residuals  # in a container: flask recalculate-residuals
```

- It prints the number of changed records. The audit log shows which ones: event `residual_recalculated_from_controls` with trigger `{"command": "recalculate-residuals"}`.
- A corrected risk that was approved goes back to **Awaiting approval**.
- Running it again changes nothing if the residuals are correct.
- If it fails, the container does not start. Check the container log for the error.

## Kubernetes (Optional)

- Package the application with a Deployment + Service.
- Use a StatefulSet for the database (or managed service).
- Mount secrets via Kubernetes Secrets or an external secret store.
- Configure liveness/readiness probes hitting `/healthz` (to be implemented).

## PostgreSQL Notes

- `psycopg[binary]` ships with the project dependencies; install `psycopg[c]` if your environment allows compiled wheels and you require additional performance.
- Connection string format: `postgresql+psycopg://user:password@host:port/database`.
- Run migrations through `flask db upgrade` as usual.
- Backup strategy: `pg_dump -Fc scaffold > scaffold.dump`.
- Tune `pool_size` and `max_overflow` via `SQLALCHEMY_ENGINE_OPTIONS` if needed.

### Database password

**Characters.** The example compose files build `DATABASE_URL` from the raw `POSTGRES_PASSWORD`,
and Postgres uses that same raw value. With those files, use only URL-safe characters in the
password: `A–Z a–z 0–9 - . _ ~`. If you write `DATABASE_URL` yourself, percent-encode other
characters (`@` → `%40`, `:` → `%3A`, `/` → `%2F`, `%` → `%25`).

A literal `@` in the password stops the app container at startup:

```
[wait-for-db] invalid DATABASE_URL 'postgresql+psycopg://scaffold:***@postgres:5432/scaffold': the password contains '@'; URL-encode special characters in the password (e.g. @ -> %40)
```

Before 2026.11.7 the app started with a mis-parsed host name and printed part of the password in
every connection error.

**Not in logs.** The backup (`backup-db.sh`, the entrypoint's `pg_isready`), restore and manual
admin backup tools give the password to `pg_dump`, `psql` and `pg_restore` through `PGPASSWORD`,
for that one process only. It is not in their log lines, error text, `restore-state.json` or
process arguments (`ps`). `wait_for_db` prints URLs with the password replaced by `***`.

**Upgrading to 2026.11.7: rotate the password.** Earlier releases wrote the password to the
backup and restore logs. Rotate it once after upgrading:

1. Set a new password on the role from an interactive `psql` in the `postgres` container, so it
   doesn't end up in shell history or process arguments:

   ```bash
   docker compose exec postgres psql -U scaffold -d scaffold
   scaffold=# \password scaffold
   ```

2. Update `POSTGRES_PASSWORD` (and `DATABASE_URL`, if you set it directly) in every env file that
   the `web`, `worker`, `db-backup` and `db-restore` services read. Changing `POSTGRES_PASSWORD` alone does
   **not** change the role's password: Postgres only applies it when the data volume is first
   created.
3. Recreate those containers (`docker compose ... up -d web worker db-backup db-restore`).

The old password may still be in older copies. Rotating makes them worthless, but clean them up
where you can:

- `docker logs` output: the json log files under `/var/lib/docker/containers/` (removed when
  the container is recreated, unless you use another logging driver);
- any log shipper or SIEM that collected container logs;
- `restore-state.json` (`last_processed.session_rotation.error`).

### Database Backups via Docker Compose

The backup helper in `docker/compose.backup.yml` expects a fully qualified `DATABASE_URL` (or `SQLALCHEMY_DATABASE_URI`). When you start the compose file, make sure Docker Compose reads the same `.env.production` that the container uses:

```bash
cd /Users/ferry/Documents/assessment-app
docker compose --env-file .env.production -f docker/compose.backup.yml up -d db-backup
```

Without the `--env-file` flag, `${DATABASE_URL}` remains empty during compose parsing and the backup loop fails with “No database URI found”. Alternatively, export `DATABASE_URL` in your shell before invoking `docker compose` or hard-code the DSN in the compose file.

### Automated Restore Companion

- `docker/compose.backup.yml` also defines a `db-restore` service that watches a queue directory (default `/restore/incoming`).
- When a dump file appears (`.sql`/`.sql.gz`, `.dump`/`.dump.gz`, `.db`/`.db.gz`), the service stops the containers listed in `RESTORE_STOP_CONTAINERS`, restores the configured database, and restarts those containers (plus any names in `RESTORE_START_CONTAINERS`).
- After the restore, and before the containers start again, the service gives every user a new
  session token, so everyone has to sign in again. The result is logged and stored in the state
  file under `last_processed.session_rotation`. See [Sessions after a restore](#sessions-after-a-restore).
- It also revokes every API token, and stores the result under
  `last_processed.api_token_revocation`. See [API tokens after a restore](#api-tokens-after-a-restore).
- Mount both `./backups:/backups` and `./restore:/restore` when running the overlay so backups and queued restores persist.
- Provide Docker API access (`/var/run/docker.sock`) and populate the relevant environment variables in `.env.production`:
  - `RESTORE_STOP_CONTAINERS` — comma-separated container names to stop before the restore (for example `assessment-app-web-1`). Add the `api` container when the API is on.
  - `RESTORE_START_CONTAINERS` — optional additional containers to start afterwards.
  - `RESTORE_WATCH_DIR`, `RESTORE_STATE_FILE`, `RESTORE_POLL_INTERVAL`, `RESTORE_STOP_TIMEOUT`, `RESTORE_STOP_WAIT_SECONDS`, `RESTORE_START_WAIT_SECONDS`, and `RESTORE_SQLITE_PATH` for advanced configuration.
- Bring the helper services online with:

  ```bash
  docker compose --env-file .env.production \
    -f docker/compose.prod.yml \
    -f docker/compose.backup.yml \
    up -d db-backup db-restore
  ```

## Secrets and Configuration

- Store secrets in environment variables or a secret manager (Vault, AWS Secrets Manager, etc.).
- Use `SECRET_KEY` rotation policies and update sessions carefully when rotating.
- Provision Microsoft Entra SAML metadata via the shared secret store so Ansible and Docker builds stay aligned. Populate the `SAML_SP_*` keys (entity ID, ACS, SLS, certificates) together with the IdP values (`SAML_IDP_*`), attribute mappings, and toggles such as `SAML_SIGN_AUTHN_REQUESTS` or `SAML_WANT_ASSERTION_SIGNED`.
- When enabling SSO, either import the generated metadata from `https://<host>/auth/login/saml/metadata` or copy the ACS/SLO URLs into the Entra enterprise application configuration.
- Leave `PASSWORD_LOGIN_ENABLED` set to `false` in production. Switch it on temporarily only for break-glass operations or automated tests that rely on the legacy email/password form.
- Configure TLS termination at the load balancer or reverse proxy layer.

## Microsoft Entra SSO Preparation

- **Enterprise application** – Create a non-gallery Entra enterprise application, switch it to SAML, and import the service provider metadata from `/auth/login/saml/metadata`.
- **Claim set** – Issue email, given name, surname, display name, object ID, UPN, and the groups claim. For large tenants enable *Groups assigned to the application* or the Microsoft Graph callout so the claim populates reliably.
- **Attribute mapping** – Align Entra claim names with the environment variables (`SAML_ATTRIBUTE_*`), choose a NameID format, and decide whether to request specific AuthN contexts (control via `SAML_REQUESTED_AUTHN_CONTEXT`).
- **Group and role gating** – Capture the object IDs for the Entra groups allowed to access the app. Add them to `SAML_ALLOWED_GROUP_IDS` and mirror role mappings in `SAML_ROLE_MAP` and the database (`Role` table).
- **Certificates and logout** – Export the IdP signing certificate and upload it via `SAML_IDP_CERT`. Provide SSO/SLO URLs and configure `SAML_LOGOUT_RETURN_URL` so the application redirects users to a friendly page once Entra completes SLO.
- **Proxy awareness** – If the app sits behind a load balancer, set `FORWARDED_ALLOW_IPS` (or the equivalent `WERKZEUG_RUNSERVER_WITH_RELOADER=0` for local testing) so `ProxyFix` trusts forwarded headers.

Refer to `docs/authentication.md` for the full end-to-end setup guide, troubleshooting matrix, and operational runbooks.

## Observability

- Consider integrating Sentry or OpenTelemetry for error/trace capture.
- Expose structured logs (JSON) to support centralised logging pipelines.

### Audit Logging & Retention

- Configure `AUDIT_LOG_PATH` so the web container writes structured JSON audit events to a persistent location (the default resolves to `<BACKUP_DIR>/logs/audit.log` when `BACKUP_DIR` is set).
- Set `AUDIT_LOG_RETENTION_DAYS` to define the lifespan for both database rows and rotated log files; the background worker enforces this window at the cadence specified by `AUDIT_LOG_PRUNE_INTERVAL_HOURS`.
- When you need an immediate cleanup (for example before creating a cold backup), run `poetry run flask --app scaffold:create_app audit-retention` (in a container: `flask audit-retention`). Pass `--retention-days` or `--log-path` to override defaults during the invocation.
- Extend the automatic ORM listener coverage by supplying a JSON mapping via `AUDIT_LOG_MODEL_EVENTS`—each entry defines the entity name, tracked fields, and operations that should be recorded without manual helper calls. The parser now falls back to Python's standard library JSON loader if Flask's deserialiser is unavailable, suppressing noisy startup warnings in container overlays.
- The retention helper logs a short summary of deleted rows and removed files whenever it prunes data, making recurring tasks easier to monitor.

### BIA Export Artefacts

- The organisation-wide BIA reports (CIA and availability consequences, data and component inventories, dependencies, tiers, authentication overview) are listed on the home page (`/`) under "Reports & exports" for signed-in users, grouped by theme with a link per format. They no longer appear on `/bia/index`. The export URLs and their login requirement are unchanged.
- The `/bia/item/<component_id>/export` HTML view reuses the on-screen context detail template with export-only styling so the same artifact works for print and PDF workflows.
- The HTML export now inlines the compiled `app.css` bundle (`tailwind.css` output) so the downloaded report renders exactly like the live `/bia/item/<id>` view even when opened offline; navigation and action buttons are still gated behind `export_mode`, keeping the focus on the content.
- CSV exports include a `bia_component_environments.csv` sheet that lists each component environment alongside authentication methods, owners, and AI adoption flags.
- The components CSV ends with a `Component Tier` column (the component's own tier as `TIER n > name`, blank when it inherits the BIA tier). CSV import resolves tiers by level, so it survives databases where tier ids differ; an unknown tier imports as "inherit" and a warning is shown. SQL exports carry component and BIA `tier_id` values instead, which SQL import keeps only when a tier with that id exists. Restoring an SQL export into a database whose tier ids differ can therefore assign a different tier, so prefer the CSV route across environments or check the tiers afterwards.
- The SQL export defines a `bia_component_environments` table (plus sequence handling) to keep environment data aligned with the CSV output for audit imports.
- New translation keys in `en.json` cover the environment-specific export labels; regenerate other locale files with `poetry run flask babel compile` when adding translations.

## Deployment Troubleshooting

- **SSO failures on first request** – Confirm all `SAML_*` environment variables
  are present in the runtime. Missing values surface as 500 errors when the app
  builds SAML settings.
- **Users see 403 after login** – Review the authentication logs for `Access
  denied` messages. The user either falls outside `SAML_ALLOWED_GROUP_IDS` or
  the group is not mapped in `SAML_ROLE_MAP` / the `aad_group_mappings` table.
- **`assertion consumer service not found`** – Check the externally visible URL
  matches `SAML_SP_ACS_URL`. Behind a proxy, verify `FORWARDED_ALLOW_IPS` and
  related header settings are correct so Flask reconstructs the original URL.
- **Logout loops to maintenance page** – Ensure `SAML_LOGOUT_RETURN_URL` points
  to a reachable URL and that the maintenance gateway is healthy.
- **Uploads fail with a plain `413` page** – The gateway, or a proxy in front of
  it, has a smaller body-size limit than 100 MB. Check `client_max_body_size` in
  the gateway config and the equivalent setting on the upstream proxy.
- **`web` stops at start with "it cannot write to"** – The mounted folders belong to
  another user. See [The app user and mounted folders](#the-app-user-and-mounted-folders).
- **`web` stops at start with a `PDF_EXPORT_` message** – The layout does not exist or the
  folder is not mounted. See [pdf_export.md](pdf_export.md).
- **Unexpected password login form** – Set `PASSWORD_LOGIN_ENABLED=false` after
  break-glass tests to return to SSO-only mode.

## Release Management Checklist

- Validate new migrations locally or in staging, then run `flask db upgrade`
  (or the equivalent task) before exposing the new release to users. Without the container
  entrypoint or Ansible, also run `flask recalculate-residuals`.
- The release that adds migration `20261107_0001` (`users.session_token`) signs every user out
  once: existing sessions and remember-me cookies hold the old numeric id. Announce it.
- Confirm environment variable changes (including `SAML_ALLOWED_GROUP_IDS`,
  `SAML_ROLE_MAP`, `SAML_REQUESTED_AUTHN_CONTEXT`, and `SAML_LOGOUT_RETURN_URL`)
  are committed to infrastructure configuration and secrets stores.
- Build and deploy the application containers or packages. For container flows,
  ensure the image tag is unique per release.
- Execute an SSO smoke test: navigate to `/auth/login`, complete the Entra
  handshake, verify role synchronisation, and perform logout to validate RelayState.
- Exercise a core business path (for example viewing `/bia/components`) to
  confirm pagination, permissions, and static assets still function.
- Monitor logs and metrics for at least one full login/logout cycle. Keep the
  previous release artefact available for quick rollback if regressions appear.

## Partial Restore

Partial restore is available from **Admin → Backup → Partial Restore**.

- Supported formats: `.db.gz`, `.db.gz.enc`, `.sql.gz`, `.sql.gz.enc`.
- Strategy: skip-existing (INSERT OR IGNORE / ON CONFLICT DO NOTHING). No data is overwritten.
  Rows that already exist are counted as skipped; a run where every table is skipped
  reports **completed**.
- PostgreSQL backups made by the app (manual and scheduled `pg_dump --format=plain`)
  are restored from their `COPY` data blocks:
  - Selected tables are restored parents-first (foreign-key order), each in its own
    savepoint, so one failing table does not stop the others.
  - After a table restores rows, its serial/identity sequence is moved past the highest
    restored id (never backwards), so new records don't collide with restored ids.
  - Rows whose foreign-key parent is missing do not fail the table. A reference to a
    table that is not part of this restore (for example `users` when the identity group
    is not selected) is set to NULL when the column allows it; any other row with a
    missing parent is skipped. The results page and the audit trail show both counts
    per table ("Rows skipped (missing parent)", "References cleared").
  - Known limitation: if two selected tables reference each other (a foreign-key cycle),
    rows of the table restored first are skipped. The current schema has no such cycle.
  - Hand-made `pg_dump --inserts` dumps are not supported for partial restore; use
    **Full Restore** for those.
- Identity tables (`users`, `roles`, `user_roles`, etc.) must be selected as a group.
- An inspection expires after 30 minutes. If it expires the administrator must re-upload the backup.
- A file lock in `{tempdir}/scaffold_partial_restore/` prevents concurrent restore runs. Stale locks (>2 hours) are auto-cleared.
- All inspect and execute actions are written to the admin audit trail.
- After a completed or partial run, every other user is signed out; the administrator who ran it
  stays signed in. See [Sessions after a restore](#sessions-after-a-restore).
- If a backup format is not supported for partial restore, use the **Full Restore** workflow instead.

## Sessions after a restore

Sessions and remember-me cookies are bound to a random per-user token (`users.session_token`),
not to the numeric user id. After a restore an id can belong to someone else; a token never can.

- **Full restore** (`db-restore` service): every user gets a new token right after the restore,
  so everyone signs in again. Logged as `session tokens rotated for N users`, and stored in the
  state file under `last_processed.session_rotation` (`rotated`, `skipped` or `failed`).
  A backup from before migration `20261107_0001` has no token column: the step is `skipped`,
  and the migration gives every user a fresh token when the app starts.
- **Partial restore**: every user except the administrator who ran it gets a new token. The
  `partial_restore_execute` audit event records `sessions_rotated` and `sessions_kept_user_id`.
- **Admin actions**: deactivating a user, setting a user's password and resetting a user's MFA
  end that user's sessions and remember-me cookies, with or without server-side (Redis) sessions.
- **Restarting the app no longer signs anyone out.** The session fingerprint is stable across
  restarts, so a restart is not a way to end sessions.

### If rotation fails

The restore itself is never undone. The results page shows a warning (partial restore), or the
restore log shows `WARNING: session token rotation failed` and the state file says `failed`
(full restore). Rotate the tokens by hand:

- **Any database**, from a shell in the app container:

  ```bash
  python -c "from scaffold import create_app; from scaffold.core.security import rotate_all_session_tokens; app = create_app(); app.app_context().push(); print(rotate_all_session_tokens(), 'users signed out')"
  ```

- **PostgreSQL**, with `psql` against the application database:

  ```sql
  UPDATE users SET session_token = replace(gen_random_uuid()::text || gen_random_uuid()::text, '-', '');
  ```

Both sign out every user, including yourself.

## Read-only API

Version 2026.12.4 adds a read-only REST API for the risk workspace, documented with
OpenAPI. It runs as its own `api` container from the same image as `web`, and it is off
until you turn it on.

### Turning it on

1. Add `api` to `COMPOSE_PROFILES` in `.env.production` (for example `COMPOSE_PROFILES=api`).
2. Start the stack with `--env-file`. The `api` service reads its settings from
   `${...}` values when compose parses the file, not from an `env_file`:

   ```bash
   docker compose --env-file .env.production -f docker/compose.prod.yml up -d
   ```

3. Check it through the gateway: `curl -fsS http://localhost:8000/api/v1/health` returns
   `{"status": "ok"}`. When the `api` service is not running, the gateway answers every
   `/api/v1/` request with a JSON 503 (`API not enabled or unavailable`).

The `web` container runs the migrations; the `api` container never does. Migration
`20261222_0001` adds the `api_tokens` table.

The API is **Docker-only in this version**. The Ansible `default_install` role (native
install) does not run it.

### Settings

| Variable | Default | Meaning |
| --- | --- | --- |
| `API_TOKEN_MAX_LIFETIME_DAYS` | `90` | Longest lifetime an admin can give a token. Lifetimes above it are not offered. |
| `API_RATE_LIMIT` | `120/minute` | Requests per token. Over the limit: 429 with `Retry-After`. |
| `API_AUTH_FAIL_RATE_LIMIT` | `20/minute` | Failed sign-ins per client IP. Over the limit, that IP gets 429 even with a valid token. |
| `API_DOCS_ENABLED` | `true` | Serve the Swagger UI and `openapi.json`. Set to `false` to hide both. |
| `API_DATABASE_URL` | *(empty: `DATABASE_URL`)* | Database URL for the API only, for example a restricted Postgres role (see below). |

The `api` container also needs these, which it gets from the same variables as `web`:

- `SECRET_KEY` and `FIELD_ENCRYPTION_KEYS`. Some user fields are encrypted, and the API
  reads them for risk owners. Without the keys, those requests fail.
- `PROXY_FIX_ENABLED` and `PROXY_FIX_X_*` (enabled by default for `api`). Behind the
  gateway, the per-IP limit only sees the real client address with these on. With them
  off, every client shares the gateway's address and one bad client can block all of them.
- `REDIS_URL` is set in the compose file, so the rate limits count across workers.

### Tokens

- Admins issue and revoke tokens at **Administration → Users → API tokens**
  (`/admin/api/tokens`), after a recent sign-in. Other roles cannot.
- A token has a name, a lifetime (1 hour, 1 day, 7 days, 30 days or 90 days, up to
  `API_TOKEN_MAX_LIFETIME_DAYS`) and a scope. The only scope is `risk:read`.
- The token is shown **once**, right after it is created. The app stores only a hash
  and the first characters (for example `aat_AbC123`), which the list and the logs show.
- Tokens are service credentials: they keep working when the admin who created them
  leaves or loses the admin role. Any admin can revoke any token.
- Issuing and revoking are in the audit log (`api_token_created`, `api_token_revoked`).
- For BI tools and other integrations, use the shortest lifetime that fits and give each
  integration its own token. Issue the new token before the old one expires, update the
  tool, then revoke the old token.

### Using the API

```bash
curl -H "Authorization: Bearer aat_..." \
  "https://<host>/api/v1/risks?status=open&page=1&page_size=50"
```

- `GET /api/v1/risks` lists risks with their linked components, controls and ticket
  links. Filters: `status` (`all`, `open`, `mitigated`, `closed`) and `updated_since`
  (ISO 8601). Paging: `page` and `page_size` (at most 200). The response headers
  `X-Total-Count` and `Link` give the total and the next page.
- `GET /api/v1/risks/{id}` returns one risk, `GET /api/v1/risk-reference` the
  severity thresholds and the allowed values.
- Swagger UI: `/api/v1/docs`. The OpenAPI document: `/api/v1/openapi.json`.
- Errors:
  - **401** when the token is missing, unknown, revoked or expired. The response is
    the same for each; the reason is only in the `api` container log.
  - **403** when the token lacks the scope.
  - **404** when the risk does not exist.
  - **422** when a query parameter is invalid. Parameters are checked before the token,
    so a bad parameter gives 422 even without a token.
  - **429** when a rate limit is reached.
- Every request except `/health` is logged by the `api` container as one line with the
  method, path, status, token prefix, failure reason and duration.
- The API sends no CORS headers, so a browser page on another site cannot call it.

### A restricted database role

`API_DATABASE_URL` lets the API connect as a role that cannot change data. The API does
write one column: it updates `api_tokens.last_used_at` on every authenticated request.
Grant that column, or every request fails. As the database owner:

```sql
CREATE ROLE scaffold_api LOGIN PASSWORD '<strong password>';
GRANT CONNECT ON DATABASE scaffold TO scaffold_api;
GRANT USAGE ON SCHEMA public TO scaffold_api;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO scaffold_api;
ALTER DEFAULT PRIVILEGES FOR ROLE scaffold IN SCHEMA public GRANT SELECT ON TABLES TO scaffold_api;
GRANT UPDATE (last_used_at) ON api_tokens TO scaffold_api;
```

Then set `API_DATABASE_URL=postgresql+psycopg://scaffold_api:<password>@postgres:5432/scaffold`.
The default privileges cover tables that later migrations create. Run the statements
again if you restore into a new database.

### API tokens after a restore

A restore can bring back tokens that were revoked, or that belong to another
environment. So every restore revokes **all** API tokens:

- **Full restore** (`db-restore` service): right after the session rotation. Logged as
  `API tokens revoked: N`, and stored in the state file under
  `last_processed.api_token_revocation` (`revoked`, `skipped` or `failed`). A backup
  from before migration `20261222_0001` has no token table: the step is `skipped`.
- **Partial restore**: after the session rotation. The `partial_restore_execute` audit
  event records `api_tokens_revoked`.

Issue new tokens afterwards and update the integrations. If the step fails, the restore
is not undone: the log or the results page shows a warning, and you revoke the tokens on
the API tokens page.

Add the `api` container to `RESTORE_STOP_CONTAINERS` (for example
`assessment_app-web-1,assessment_app-api-1`), so it does not serve requests while the
database is restored.
