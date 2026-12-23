---
type: decision
id: 20261222-0850-api-v1-risk-resource-shape
date: 2026-12-22
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/api/
  - scaffold/apps/risk/services.py
tags: [api, risk, openapi]
participants: [Ferry Stelte, Claude]
---

# API v1 exposes risks with nested linked entities, read-only

## Context

v1 covers only the risk workspace, and the client should be read-only.
Consumers include BI tools (bulk and incremental pulls), scripts, apps and
people. `serialize_risk()` already produces a complete risk JSON with embedded
component and control references and owner objects (id, name, email). The
in-app `/api/risks` blueprint (session auth, admin-only, read and write) stays
unchanged.

## Options Considered

- **A: Linked entities reached only through the risk (chosen).** All of
  them fall under `risk:read`, and BIA or CSA objects are never exposed
  outside the context of a risk. They are embedded, with no separate
  sub-routes.
- B: Top-level `/components` and `/controls`. Those belong to other domains
  and would need their own scopes, so they are deferred.

## Decision

- Versioned prefix `/api/v1`. GET only.
- `GET /risks` lists risks with pagination (`page`, `page_size` default 50,
  max 200, `X-Total-Count` and `Link` headers). Filters: `status`
  (open|mitigated|closed|all, default all) and `updated_since`.
- `GET /risks/{id}` returns one risk. Linked components, controls, ticket
  links and impact areas are **embedded** in the risk payload.
- Scope challenge: the nested sub-resources (`/risks/{id}/components`,
  `/controls`, `/ticket-links`) and the `severity`, `component_id` and
  `treatment_owner_id` filters were dropped. The sub-resources only
  duplicated embedded data, and no consumer needs the extra filters yet.
  Either can be added later without breaking changes.
- `GET /risk-reference` returns severity thresholds and enum values.
- `GET /health` is unauthenticated. `openapi.json` and `docs` (Swagger UI)
  are also served.
- The response shape comes from `serialize_risk()` and is documented with
  marshmallow schemas. Users appear as `{id, name, email}`, matching the
  existing serializer.

## Consequences

### Positive
- ✅ A single scope (`risk:read`) covers everything in v1.
- ✅ `updated_since` lets BI tools sync incrementally.
- ✅ The JSON shape matches the existing in-app API.

### Negative
- ⚠️ User emails leave the application. Token holders effectively get read
  access to owner contact data, so this should be mentioned in the admin
  token UI and the docs.
- ⚠️ A bulk "all components" view needs flattening on the client side.
