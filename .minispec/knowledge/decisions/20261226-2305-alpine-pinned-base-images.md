---
type: decision
id: 20261226-2305-alpine-pinned-base-images
date: 2026-12-26
status: accepted
supersedes: null
superseded_by: null
impacts:
  - docker/Dockerfile
  - docker/backup/Dockerfile
  - docker/restore/Dockerfile
  - .github/dependabot.yml
tags: [docker, security, supply-chain]
participants: [Ferry Stelte, Claude]
---

# Alpine base images, pinned by release and digest

## Context

The images were built on `python:3.14-slim-trixie`, a tag that moves, with far more packages than the app needs. The owner wants fixed releases because of the risk of supply-chain attacks.

## Options Considered

- **A: The Python image on a fixed Alpine release, with tag and digest (chosen).**
- B: Wolfi. Rejected: a rolling distribution.
- C: Debian slim with a digest. Rejected: keeps most findings.

## Decision

- One pinned base for the three images. Compiler and Poetry only exist in a build stage.
- `apk upgrade` runs in every build; the weekly build applies security updates of the release.
- Dependabot proposes a newer tag and digest as a pull request.
- Build tools, helper packages and the Tailwind binary are pinned by hash.

## Consequences

### Positive
- ✅ 80 instead of 298 OS packages in the app image, no critical findings.
- ✅ The same input gives the same base, everywhere.

### Negative
- ⚠️ Somebody has to review and merge the pull requests of Dependabot.
- ⚠️ `lxml` and `xmlsec` are compiled in the build, which makes a build without cache slow.

## Related Decisions

- [[20261226-2300-pdf-export-weasyprint-no-browser]]
- [[20261226-2355-app-image-runs-as-non-root]]
