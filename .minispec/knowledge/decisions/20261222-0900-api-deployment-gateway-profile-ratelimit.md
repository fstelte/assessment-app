---
type: decision
id: 20261222-0900-api-deployment-gateway-profile-ratelimit
date: 2026-12-22
status: accepted
supersedes: null
superseded_by: null
impacts:
  - docker/example.compose.prod.yml
  - docker/example.compose.prod.ghcr.yml
  - docker/example.compose.dev.yml
  - docker/nginx/nginx.conf
  - docs/deployment.md
tags: [api, docker, nginx, operations, security]
participants: [Ferry Stelte, Claude]
---

# The API is an opt-in compose service behind the gateway at /api/v1, with per-token rate limits

## Context

The API runs as its own container (decision
20261222-0830-public-api-separate-flask-factory). The `gateway` nginx
currently proxies everything to `web:8000` and already provides TLS,
CrowdSec and logging. `flask_limiter` is already available, with Redis
running. Constitution principle II requires secure defaults.

## Options Considered

- **A: Path-based routing in the existing gateway (chosen).**
- B: A separate published port or hostname with its own TLS. More ops work.

## Decision

- nginx proxies `location /api/v1/` to `api:8000`. Every other path,
  including the legacy in-app `/api/risks`, still goes to `web`.
- The `api` compose service sits under `profiles: ["api"]`, so it is off
  unless the deployment enables it. When it isn't running, `/api/v1/`
  returns a JSON 503 (`API not enabled`), not the maintenance page.
- Per-token rate limit through flask-limiter on Redis, keyed by token id.
  `API_RATE_LIMIT` defaults to `120/minute`, and requests over the limit get
  a 429.
- Logging: token creation and revocation go to the audit log. Each request
  updates `last_used_at` and writes a structured access log line (token
  prefix, method, path, status). There are no audit rows per request.
- The container healthcheck uses the unauthenticated `GET /api/v1/health`.

## Consequences

### Positive
- ✅ Existing deployments don't gain a new exposed surface on upgrade.
- ✅ TLS, CrowdSec and the domain are reused, and no new firewall ports are
  needed.
- ✅ Abusive or buggy clients are throttled per token.

### Negative
- ⚠️ The API can't be firewalled separately from the UI at network level
  (path-based ACLs in nginx remain possible).
- ⚠️ nginx must handle the upstream not existing when the profile is off.
