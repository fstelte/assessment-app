"""Impact areas on threat scenarios and PASTA risk conclusions

Feature 20261208-063256-threat-risk-impact-areas:

- New nullable JSON column ``impact_areas`` on ``threat_scenarios`` and
  ``pasta_risk_conclusions``: a sorted list of ``RiskImpactArea`` values
  (decision 20261208-0641). NULL means no areas.
- Copies the areas of every linked or published risk to its source, so the next
  sync or publish does not erase them (decision 20261208-0635). The risks
  themselves are not changed.

Downgrade drops both columns; the risks keep their areas.

Revision ID: 20261208_0001
Revises: 20261129_0001
Create Date: 2026-12-08 08:00:00.000000
"""

from __future__ import annotations

from collections import defaultdict

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "20261208_0001"
down_revision = "20261129_0001"
branch_labels = None
depends_on = None

# Table -> column that points to the risk.
_SOURCES = {
    "threat_scenarios": "risk_id",
    "pasta_risk_conclusions": "published_risk_id",
}


def upgrade() -> None:
    for table in _SOURCES:
        with op.batch_alter_table(table) as batch_op:
            batch_op.add_column(sa.Column("impact_areas", sa.JSON(), nullable=True))

    conn = op.get_bind()
    links = sa.table("risk_impact_areas", sa.column("risk_id", sa.Integer), sa.column("area", sa.String))
    areas_by_risk: dict[int, list[str]] = defaultdict(list)
    for risk_id, area in conn.execute(sa.select(links.c.risk_id, links.c.area)):
        areas_by_risk[risk_id].append(area)

    for table, risk_column in _SOURCES.items():
        source = sa.table(table, sa.column(risk_column, sa.Integer), sa.column("impact_areas", sa.JSON))
        for risk_id, areas in areas_by_risk.items():
            conn.execute(
                source.update().where(source.c[risk_column] == risk_id).values(impact_areas=sorted(areas))
            )


def downgrade() -> None:
    for table in _SOURCES:
        with op.batch_alter_table(table) as batch_op:
            batch_op.drop_column("impact_areas")
