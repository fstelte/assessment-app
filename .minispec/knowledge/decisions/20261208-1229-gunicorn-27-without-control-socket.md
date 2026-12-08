---
type: decision
id: 20261208-1229-gunicorn-27-without-control-socket
date: 2026-12-08
status: accepted
supersedes: null
superseded_by: null
impacts:
  - pyproject.toml
  - docker/entrypoint.sh
  - ansible/roles/default_install/templates/scaffold.service.j2
tags: [security, dependencies, gunicorn, deployment]
participants: [Ferry Stelte, Claude]
---

# Gunicorn 27 runs without its control socket

## Context

Snyk reports HTTP request smuggling in gunicorn 23.0.0, fixed in 27.0.0. Since 25.1,
gunicorn opens a local Unix socket by default, through which `gunicornc` can change
the number of workers, reload or stop the server. The app does not use this.

## Options Considered

- **A: Turn the socket off with `--no-control-socket` (chosen).**
- B: Keep the default. Only the user running gunicorn can open the socket, but it adds
  a management interface that nobody uses.

## Decision

Gunicorn goes to `^27.0.1`. The Docker entrypoint and the Ansible systemd unit both
pass `--no-control-socket`.

## Consequences

### Positive
- ✅ The upgrade adds no new management interface.

### Negative
- ⚠️ `gunicornc` does not work unless the option is removed.
- ⚠️ Gunicorn versions before 25.1 do not know the option, so a rollback must restore
  the start commands together with the lock file.
