"""Migration 20261208_0001: impact areas on threat scenarios and PASTA conclusions.

Feature 20261208-063256-threat-risk-impact-areas (Task 1). Risk 1 belongs to a
scenario, risk 2 to a PASTA conclusion, risk 3 is manual, and risk 4 belongs to
a scenario but has no areas.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest
import sqlalchemy as sa

_MIGRATION = Path(__file__).resolve().parents[1] / "migrations/versions/20261208_0001_threat_impact_areas.py"

_SETUP = [
    "CREATE TABLE risk_items (id INTEGER PRIMARY KEY)",
    "CREATE TABLE risk_impact_areas (id INTEGER PRIMARY KEY, "
    "risk_id INTEGER NOT NULL REFERENCES risk_items(id), area VARCHAR(12) NOT NULL)",
    "CREATE TABLE threat_scenarios (id INTEGER PRIMARY KEY, risk_id INTEGER REFERENCES risk_items(id))",
    "CREATE TABLE pasta_risk_conclusions (id INTEGER PRIMARY KEY, "
    "published_risk_id INTEGER UNIQUE REFERENCES risk_items(id))",
    "INSERT INTO risk_items (id) VALUES (1), (2), (3), (4)",
    "INSERT INTO risk_impact_areas (risk_id, area) VALUES "
    "(1, 'privacy'), (1, 'financial'), (2, 'regulatory'), (3, 'operational')",
    "INSERT INTO threat_scenarios (id, risk_id) VALUES (10, 1), (11, 4), (12, NULL)",
    "INSERT INTO pasta_risk_conclusions (id, published_risk_id) VALUES (20, 2), (21, NULL)",
]


def _run(conn, fn):
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    with Operations.context(MigrationContext.configure(conn)):
        fn()


def _areas(conn, table):
    rows = conn.execute(sa.text(f"SELECT id, impact_areas FROM {table} ORDER BY id"))  # nosec B608
    return {row_id: json.loads(areas) if areas else None for row_id, areas in rows}


def _risk_areas(conn):
    return conn.execute(sa.text("SELECT risk_id, area FROM risk_impact_areas ORDER BY id")).fetchall()


_RISK_AREAS = [(1, "privacy"), (1, "financial"), (2, "regulatory"), (3, "operational")]


@pytest.fixture
def migrated():
    spec = importlib.util.spec_from_file_location("mig_20261208_0001", _MIGRATION)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        for statement in _SETUP:
            conn.execute(sa.text(statement))
        _run(conn, migration.upgrade)
        yield migration, conn
    engine.dispose()


def test_upgrade_copies_areas_to_their_source(migrated):
    _migration, conn = migrated

    assert _areas(conn, "threat_scenarios") == {10: ["financial", "privacy"], 11: None, 12: None}
    assert _areas(conn, "pasta_risk_conclusions") == {20: ["regulatory"], 21: None}
    assert _risk_areas(conn) == _RISK_AREAS


def test_downgrade_drops_the_columns_and_keeps_risk_areas(migrated):
    migration, conn = migrated

    _run(conn, migration.downgrade)

    for table in ("threat_scenarios", "pasta_risk_conclusions"):
        assert "impact_areas" not in {column["name"] for column in sa.inspect(conn).get_columns(table)}
    assert _risk_areas(conn) == _RISK_AREAS
