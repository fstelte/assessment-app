# Release notes: read-only API for the risk workspace

Version `2026.12.4`.

## What's new

- **A REST API for risks.** Other tools can read the risk workspace over HTTPS:
  - `GET /api/v1/risks`: all risks, with their linked components, controls and ticket
    links. Filter with `status` (`all`, `open`, `mitigated`, `closed`) and
    `updated_since`. Results come in pages of up to 200.
  - `GET /api/v1/risks/{id}`: one risk.
  - `GET /api/v1/risk-reference`: the severity thresholds and the allowed values.
- **Swagger UI.** The API is described in OpenAPI. Browse it at `/api/v1/docs`, or
  download `/api/v1/openapi.json` to generate a client.
- **Read-only.** The API cannot create, change or delete anything.
- **The app is now called Kola.** The browser tab, navigation and sign-in page show the
  Kola name and logo, with Kola favicons. Colours follow the Kola brand: warm dark
  surfaces, orange primary buttons with dark text, and Kola status colours. Headings use
  Space Grotesk and body text Inter, both served by the app itself. Dark stays the
  default; light can still be chosen in the profile. The MFA issuer name, API title and
  configuration are unchanged, so existing authenticator entries keep working.
- **Its own container.** The API runs as the `api` service, from the same image as the
  app. It is off until an operator turns it on.

## Tokens

- Every request needs a token: `Authorization: Bearer aat_...`.
- Only admins can issue and revoke tokens, at **Administration → Users → API tokens**,
  after a recent sign-in.
- Each token has a name, a lifetime (1 hour, 1 day, 7 days, 30 days or 90 days) and the
  scope `risk:read`. There are no tokens without an expiry date.
- The token is shown once, when it is created. The app stores only a hash.
- Tokens keep working when the admin who created them leaves. Any admin can revoke any
  token, and a revoked token stops working at once.
- Issuing and revoking are in the audit log (`api_token_created`, `api_token_revoked`).

## Security

- A wrong, expired or revoked token gets the same `401` answer, so the response does not
  say which one it was. The reason is in the `api` container log.
- Each token can make 120 requests per minute. A client IP with 20 failed sign-ins in a
  minute is blocked for the rest of that minute.
- Each request is logged with the token's first characters, never the whole token.
- The API sends strict security headers and no CORS headers.

## Behaviour changes to be aware of

- **Every restore revokes all API tokens.** This applies to the full restore by the
  `db-restore` service and to the partial restore in the admin pages. Issue new tokens
  afterwards. The older `/api/risks` endpoint, which uses the browser session, does not
  change.

## Upgrade

- Migration `20261222_0001` adds the table `api_tokens`.
- New dependency: flask-smorest.
- New settings, all optional: `API_TOKEN_MAX_LIFETIME_DAYS` (90), `API_RATE_LIMIT`
  (`120/minute`), `API_AUTH_FAIL_RATE_LIMIT` (`20/minute`), `API_DOCS_ENABLED` (`true`)
  and `API_DATABASE_URL` (empty).
- To turn the API on:
  1. Add `api` to `COMPOSE_PROFILES`.
  2. Start compose with `--env-file .env.production`.
  3. Add `assessment_app-api-1` to `RESTORE_STOP_CONTAINERS`.
- The `api` container needs `FIELD_ENCRYPTION_KEYS`, and `PROXY_FIX_ENABLED` must stay on
  behind the gateway.
- If you give the API its own database role with `API_DATABASE_URL`, that role also
  needs `UPDATE` on `api_tokens.last_used_at`.

Details: "Read-only API" in `docs/deployment.md`.

## Known limitations and follow-ups

- Docker only. The native Ansible install does not run the API.
- Only risks. Other workspaces, and writing data, may follow in later versions.
- `last_used_at` is written on every request. If that becomes a load problem, it can be
  written less often.
- Not yet checked on a running Docker stack: the gateway routing, the `api` profile and
  the migration on PostgreSQL.
