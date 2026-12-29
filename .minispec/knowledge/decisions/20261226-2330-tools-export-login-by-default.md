---
type: decision
id: 20261226-2330-tools-export-login-by-default
date: 2026-12-26
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/apps/tools/routes.py
  - scaffold/config.py
tags: [security, tools, access]
participants: [Ferry Stelte, Claude]
---

# The tool PDF export asks for a login by default

## Context

`POST /tools/export-pdf` was open to everyone. The tool pages are public. Without a browser the leak is closed, but anonymous visitors could still use processor time.

## Options Considered

- **A: A setting, with login required by default (chosen).**
- B: Always a login. Rejected: some deployments offer the tools to visitors.
- C: No login, only limits. Rejected as the default.

## Decision

- `TOOLS_PDF_EXPORT_REQUIRE_LOGIN` is `true` by default.
- There is always a rate limit and a size limit.
- The pages and the results on screen stay public.
- Every export is in the audit log as `tools.exported`.

## Consequences

### Positive
- ✅ Safe by default; opening it is a conscious choice.

### Negative
- ⚠️ Anonymous visitors lose the export after the upgrade. The page says why.

## Related Decisions

- [[20261226-2335-tools-export-server-renders-from-answers]]
