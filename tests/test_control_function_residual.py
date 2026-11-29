"""Control CSF function and the residual reduction it drives.

Feature 20261129-125630-control-csf-function-reduces-risk.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
import sqlalchemy as sa

from scaffold.apps.csa.models import Control, CsfFunction
from scaffold.extensions import db
from scaffold.models.audit import AuditLog

_MIGRATION = Path(__file__).resolve().parents[1] / "migrations/versions/20261129_0001_csa_control_function.py"


def _control(name: str = "Access control", function: CsfFunction | None = None) -> Control:
    control = Control()
    control.domain = name
    control.section = name
    control.function = function
    db.session.add(control)
    db.session.commit()
    return control


# ---------------------------------------------------------------------------
# Task 1: model, migration and audit field
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("function", [*CsfFunction, None])
def test_control_function_round_trips(app, function):
    control = _control(function=function)

    db.session.expire_all()
    assert db.session.get(Control, control.id).function is function


def test_control_function_change_is_audited(app):
    control = _control()
    control.function = CsfFunction.PROTECT
    db.session.commit()

    entries = AuditLog.query.filter_by(target_type="csa_control", target_id=str(control.id)).all()
    assert any("function" in str(entry.payload) and "protect" in str(entry.payload) for entry in entries)


def _run_migration(conn, fn_name: str) -> None:
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    spec = importlib.util.spec_from_file_location("mig_20261129_0001", _MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with Operations.context(MigrationContext.configure(conn)):
        getattr(module, fn_name)()


def test_migration_adds_and_drops_function_column():
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(sa.text("CREATE TABLE csa_controls (id INTEGER PRIMARY KEY, domain VARCHAR(255) NOT NULL)"))
        conn.execute(sa.text("INSERT INTO csa_controls (id, domain) VALUES (1, 'Existing')"))

        _run_migration(conn, "upgrade")
        assert "function" in {c["name"] for c in sa.inspect(conn).get_columns("csa_controls")}
        assert conn.execute(sa.text("SELECT function FROM csa_controls")).scalar() is None

        _run_migration(conn, "downgrade")
        assert "function" not in {c["name"] for c in sa.inspect(conn).get_columns("csa_controls")}
