"""Configurable values for MTD, RTO, RPO and MASL

Feature 20261217-082705-description-configurable-default:

- New table ``bia_recovery_options`` with the choices that admins manage, filled
  with the default durations and service levels (decision 20261217-0840).
- Stored availability requirements are not changed (decision 20261217-0829).

Downgrade drops the table, including values that admins added.

Revision ID: 20261217_0001
Revises: 20261208_0001
Create Date: 2026-12-17 09:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "20261217_0001"
down_revision = "20261208_0001"
branch_labels = None
depends_on = None

_DEFAULTS = {
    "duration": (
        "0 Hours",
        "1 Hour",
        "2 Hours",
        "4 Hours",
        "8 Hours",
        "1 working day",
        "2 working days",
        "5 working days",
        "1 week",
        "2 weeks",
    ),
    "service_level": ("99,9%", "99,8%", "99,5%", "99%", "98%", "95%", "90%"),
}


def upgrade() -> None:
    options = op.create_table(
        "bia_recovery_options",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("label", sa.String(255), nullable=False),
        sa.UniqueConstraint("kind", "label", name="uq_bia_recovery_options_kind_label"),
    )
    op.bulk_insert(options, [{"kind": kind, "label": label} for kind, labels in _DEFAULTS.items() for label in labels])


def downgrade() -> None:
    op.drop_table("bia_recovery_options")
