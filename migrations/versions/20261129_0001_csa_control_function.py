"""CSA control NIST CSF 2.0 function

Feature 20261129-125630-control-csf-function-reduces-risk:

- New ``csa_control_function`` enum (govern | identify | protect | detect |
  respond | recover) and nullable ``csa_controls.function``
  (decision 20261129-1312). NULL means "not classified"; such a control never
  lowers a residual.
- No backfill: admins re-run the built-in ISO/NIST import to fill the column
  (release notes).

SQLite stores the enum as a plain string without a CHECK constraint, matching
20261128_0001. Downgrade drops the column and, on PostgreSQL, the type.

Revision ID: 20261129_0001
Revises: 20261128_0001
Create Date: 2026-11-29 13:30:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision = "20261129_0001"
down_revision = "20261128_0001"
branch_labels = None
depends_on = None

FUNCTION_VALUES = ("govern", "identify", "protect", "detect", "respond", "recover")


def upgrade() -> None:
    bind = op.get_bind()

    if bind.dialect.name == "postgresql":
        postgresql.ENUM(*FUNCTION_VALUES, name="csa_control_function").create(bind, checkfirst=True)
        function_type: sa.types.TypeEngine = postgresql.ENUM(
            *FUNCTION_VALUES, name="csa_control_function", create_type=False
        )
    else:
        function_type = sa.Enum(*FUNCTION_VALUES, name="csa_control_function", create_constraint=False)

    with op.batch_alter_table("csa_controls") as batch_op:
        batch_op.add_column(sa.Column("function", function_type, nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("csa_controls") as batch_op:
        batch_op.drop_column("function")

    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP TYPE IF EXISTS csa_control_function")
