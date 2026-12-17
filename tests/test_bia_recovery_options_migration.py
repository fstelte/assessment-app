"""Migration 20261217_0001: the configurable recovery options and their order.

Feature 20261217-082705-description-configurable-default (Task 2).
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
import sqlalchemy as sa

from scaffold.apps.bia.models import RecoveryOption, recovery_option_key, recovery_options
from scaffold.extensions import db

_MIGRATION = Path(__file__).resolve().parents[1] / "migrations/versions/20261217_0001_bia_recovery_options.py"

_DURATIONS = [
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
]
_SERVICE_LEVELS = ["99,9%", "99,8%", "99,5%", "99%", "98%", "95%", "90%"]


def _run(conn, fn):
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    with Operations.context(MigrationContext.configure(conn)):
        fn()


@pytest.fixture
def migrated():
    spec = importlib.util.spec_from_file_location("mig_20261217_0001", _MIGRATION)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(sa.text("CREATE TABLE bia_availability_requirements (id INTEGER PRIMARY KEY, mtd TEXT)"))
        conn.execute(sa.text("INSERT INTO bia_availability_requirements VALUES (1, '24h')"))
        _run(conn, migration.upgrade)
        yield migration, conn
    engine.dispose()


def _stored_mtd(conn):
    return conn.execute(sa.text("SELECT mtd FROM bia_availability_requirements")).scalar_one()


def test_upgrade_adds_the_defaults_and_keeps_stored_values(migrated):
    _migration, conn = migrated

    rows = conn.execute(sa.text("SELECT kind, label FROM bia_recovery_options ORDER BY id")).fetchall()

    assert [label for kind, label in rows if kind == "duration"] == _DURATIONS
    assert [label for kind, label in rows if kind == "service_level"] == _SERVICE_LEVELS
    keys = [(kind, recovery_option_key(kind, label)) for kind, label in rows]
    assert all(key is not None for _kind, key in keys)
    assert len(set(keys)) == len(rows) == 17
    assert _stored_mtd(conn) == "24h"


def test_downgrade_drops_only_the_options(migrated):
    migration, conn = migrated

    _run(conn, migration.downgrade)

    assert not sa.inspect(conn).has_table("bia_recovery_options")
    assert _stored_mtd(conn) == "24h"


def test_recovery_options_are_ordered_by_value(app):
    durations = [*_DURATIONS, "1 day"]
    db.session.add_all(RecoveryOption(kind="duration", label=label) for label in reversed(durations))
    db.session.add_all(RecoveryOption(kind="service_level", label=label) for label in reversed(_SERVICE_LEVELS))
    db.session.commit()

    labels = [option.label for option in recovery_options("duration")]

    assert labels == [*_DURATIONS[:5], "1 day", *_DURATIONS[5:]]
    assert [option.label for option in recovery_options("service_level")] == _SERVICE_LEVELS
