---
type: decision
id: 20261207-1039-stale-residuals-repaired-during-upgrade
date: 2026-12-07
status: accepted
supersedes: null
superseded_by: null
impacts:
  - scaffold/__init__.py
  - docker/entrypoint.sh
  - ansible/roles/default_install/tasks/main.yml
tags: [csa, threat, risk, residual, upgrade]
participants: [Ferry Stelte, Claude]
---

# Residuals left stale by earlier CSA deletions are repaired during the upgrade

## Context

Deleting a reviewed D/E/OE assessment did not recalculate the residuals of linked
threat scenarios and risks. Recalculating on deletion only fixes future
deletions. Records affected by earlier ones still understate the risk.

## Options Considered

- A: a CLI command that an admin runs once: rejected. It can be forgotten.
- **B: automatically during the upgrade (chosen).**
- C: only a release note asking users to re-save: rejected. Nobody can easily
  see which records are wrong.

## Decision

The repair runs automatically after `flask db upgrade`, as an idempotent CLI
command, the same way `encrypt-existing-secrets` runs in `docker/entrypoint.sh`.
The Ansible `default_install` role, which does not use that entrypoint, runs it
too. It reuses `recalculate_residuals_for_controls`. It is not an Alembic
migration, because a migration should not depend on application code.

## Consequences

- ✅ Every installation is repaired without a manual step.
- ✅ A record that is already correct is not changed or audited again.
- ⚠️ The container runs the command at every start, not only after an upgrade.
- ⚠️ A corrected risk can lose its risk owner approval during a deploy. The
  release notes must say so.

## Related Decisions

- [[20261129-1311-control-residual-recalc-on-save-and-review]]
- [[20261118-1039-risk-approval-scope-and-reset]]
