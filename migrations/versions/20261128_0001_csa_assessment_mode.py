"""CSA assessment mode and D/E/OE yes/no answers

Feature 20261128-193500-csa-design-existence-operating-effectiveness:

- New ``csa_assessment_mode`` enum (``standard`` | ``deoe``) and
  ``csa_assessments.mode`` (NOT NULL, server default ``standard``), so every
  existing assessment keeps its current behaviour (decision 20261128-1917).
- ``csa_assessment_dimension`` gains ``existence`` and
  ``operating_effectiveness``; ``design`` is shared between modes.
- ``csa_assessment_responses.is_met`` (nullable boolean) holds the D/E/OE
  yes/no answer; NULL means not answered (decision 20261128-1925).

On PostgreSQL the new dimension values are added in an autocommit block,
because ``ALTER TYPE ... ADD VALUE`` cannot be used inside the transaction
that adds it. SQLite stores these enums as plain strings without a CHECK
constraint, so only the columns are added there.

Downgrade drops both columns and the ``csa_assessment_mode`` type. The two
dimension values stay on PostgreSQL, which cannot remove enum values.

Revision ID: 20261128_0001
Revises: 20261119_0001
Create Date: 2026-11-28 20:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision = "20261128_0001"
down_revision = "20261119_0001"
branch_labels = None
depends_on = None

MODE_VALUES = ("standard", "deoe")
NEW_DIMENSION_VALUES = ("existence", "operating_effectiveness")


def upgrade() -> None:
    bind = op.get_bind()

    if bind.dialect.name == "postgresql":
        postgresql.ENUM(*MODE_VALUES, name="csa_assessment_mode").create(bind, checkfirst=True)
        mode_type: sa.types.TypeEngine = postgresql.ENUM(*MODE_VALUES, name="csa_assessment_mode", create_type=False)
        with op.get_context().autocommit_block():
            for value in NEW_DIMENSION_VALUES:
                op.execute(f"ALTER TYPE csa_assessment_dimension ADD VALUE IF NOT EXISTS '{value}'")
    else:
        mode_type = sa.Enum(*MODE_VALUES, name="csa_assessment_mode", create_constraint=False)

    with op.batch_alter_table("csa_assessments") as batch_op:
        batch_op.add_column(sa.Column("mode", mode_type, nullable=False, server_default="standard"))

    with op.batch_alter_table("csa_assessment_responses") as batch_op:
        batch_op.add_column(sa.Column("is_met", sa.Boolean(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("csa_assessment_responses") as batch_op:
        batch_op.drop_column("is_met")

    with op.batch_alter_table("csa_assessments") as batch_op:
        batch_op.drop_column("mode")

    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP TYPE IF EXISTS csa_assessment_mode")
