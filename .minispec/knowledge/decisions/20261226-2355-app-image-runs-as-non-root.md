---
type: decision
id: 20261226-2355-app-image-runs-as-non-root
date: 2026-12-26
status: accepted
supersedes: null
superseded_by: null
impacts:
  - docker/Dockerfile
  - docker/check_folders.py
  - docker/example.compose.dev.yml
  - docs/deployment.md
tags: [docker, security, deployment]
participants: [Ferry Stelte, Claude]
---

# The app image runs as a normal user

## Context

The app ran as root in its container. A mistake in the app then has more effect than needed.

## Options Considered

- **A: A fixed user in the image, and a check at start (chosen).**
- B: Start as root, change the owner and then drop the rights. Rejected: the container still needs root.
- C: Stay root.

## Decision

- `web`, `worker` and `api` run as `app` (uid and gid 10001). The code belongs to root.
- At start `docker/check_folders.py` checks the folders the app writes to. If one is not writable, the start stops and shows the `chown` command.
- The backup and restore helpers stay root; restore needs the Docker socket.

## Consequences

### Positive
- ✅ The app cannot change its own code or the system.

### Negative
- ⚠️ Every existing deployment has to change the owner of its folders once.

## Related Decisions

- [[20261226-2305-alpine-pinned-base-images]]
