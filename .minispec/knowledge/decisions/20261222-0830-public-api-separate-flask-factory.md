---
type: decision
id: 20261222-0830-public-api-separate-flask-factory
date: 2026-12-22
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/__init__.py
  - scaffold/api_app.py
  - scaffold/apps/api/
  - docker/example.compose.prod.yml
  - docker/example.compose.prod.ghcr.yml
tags: [api, openapi, docker, architecture]
participants: [Ferry Stelte, Claude]
---

# The public API runs as its own Flask app factory in its own container

## Context

We need a read-only, Swagger-documented API for risk workspace data that runs
in a separate container. The constitution names Flask and SQLAlchemy as the
authoritative stack. The `worker` service already runs the same image with a
different command. Risk serialization (`serialize_risk()`) already exists.

## Options Considered

- **A: Same codebase, second app factory `create_api_app()`, same image (chosen).**
- B: A FastAPI service that shares the models. It adds a second framework,
  and Flask-SQLAlchemy models are awkward to use outside a Flask app context.
- C: A separate codebase and image. Models and serializers would be
  duplicated and drift with every migration.

## Decision

- A new `create_api_app()` factory registers only the API blueprints. It has
  no login manager, CSRF, templates, admin or UI blueprints.
- flask-smorest (with marshmallow schemas) generates the OpenAPI 3 spec and
  serves Swagger UI.
- The API runs in a new compose service, `api`, that uses the same Docker
  image as `web` and starts gunicorn with `scaffold:create_api_app()`.

## Consequences

### Positive
- ✅ Domain models and serializers are reused, so there is no drift.
- ✅ The API scales, restarts and is exposed separately from the web UI.
- ✅ The attack surface is small, because only API routes exist in that process.

### Negative
- ⚠️ The API image carries the full web app code (larger than strictly needed).
- ⚠️ New dependency: flask-smorest (and marshmallow).
