"""Control CSF function and the residual reduction it drives.

Feature 20261129-125630-control-csf-function-reduces-risk.
"""

from __future__ import annotations

import importlib.util
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import sqlalchemy as sa
from flask import g, request_started

from scaffold import create_app
from scaffold.apps.csa.models import (
    Assessment,
    AssessmentDimension,
    AssessmentMode,
    AssessmentResponse,
    AssessmentStatus,
    AssessmentTemplate,
    Control,
    CsfFunction,
    DEOE_ASPECTS,
)
from scaffold.apps.csa.services import apply_reduction, control_effect, deoe_level
from scaffold.config import Settings
from scaffold.extensions import db
from scaffold.models.audit import AuditLog

_MIGRATION = Path(__file__).resolve().parents[1] / "migrations/versions/20261129_0001_csa_control_function.py"


@pytest.fixture
def app():
    """Like conftest's app, plus the threat and full risk modules."""

    settings = Settings(
        secret_key="test-secret",
        database_url="sqlite:///:memory:",
        session_cookie_secure=False,
        session_cookie_httponly=True,
        session_cookie_samesite="Lax",
        audit_log_retention_days=0,
        app_modules=[
            "scaffold.apps.auth.routes",
            "scaffold.apps.admin",
            "scaffold.apps.bia",
            "scaffold.apps.csa",
            "scaffold.apps.risk",
            "scaffold.apps.ssp",
            "scaffold.apps.template",
            "scaffold.apps.threat",
        ],
        password_login_enabled=True,
    )
    flask_app = create_app(settings)
    flask_app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)

    def _reset_login_cache(sender, **extra):
        g.pop("_login_user", None)

    request_started.connect(_reset_login_cache, flask_app)
    with flask_app.app_context():
        db.create_all()
        yield flask_app
        db.session.remove()
        db.drop_all()


def _control(name: str = "Access control", function: CsfFunction | None = None) -> Control:
    control = Control()
    control.domain = name
    control.section = name
    control.function = function
    template = AssessmentTemplate()
    template.control = control
    template.name = name
    db.session.add_all([control, template])
    db.session.commit()
    return control


_YES_NO = {"y": True, "n": False, "-": None}


def _assess(
    control: Control,
    answers: str,
    *,
    status: AssessmentStatus = AssessmentStatus.REVIEWED,
    mode: AssessmentMode = AssessmentMode.DEOE,
    reviewed_at: datetime | None = None,
) -> Assessment:
    """Add an assessment; ``answers`` is three chars for D, E, OE: y / n / - (unanswered)."""

    assessment = Assessment()
    assessment.template = control.templates[0]
    assessment.mode = mode
    assessment.status = status
    if status is AssessmentStatus.REVIEWED:
        assessment.reviewed_at = reviewed_at or datetime.now(UTC)
    for aspect, answer in zip(DEOE_ASPECTS, answers):
        response = AssessmentResponse()
        response.assessment = assessment
        response.dimension = AssessmentDimension(aspect)
        response.question_text = aspect
        response.is_met = _YES_NO[answer]
        db.session.add(response)
    db.session.add(assessment)
    db.session.commit()
    return assessment


def _assessed(name: str, function: CsfFunction | None, answers: str) -> Control:
    control = _control(name, function)
    _assess(control, answers)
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


# ---------------------------------------------------------------------------
# Task 2: reduction service
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("answers", "level"),
    [
        ("yyy", 2),
        ("yyn", 1),
        ("yy-", 1),
        ("yny", 0),
        ("y-y", 0),
        ("ynn", 0),
        ("nyy", 0),
        ("-yy", 0),
        ("nnn", 0),
    ],
)
def test_deoe_level_cascade(app, answers, level):
    assert deoe_level(_assessed("C", CsfFunction.PROTECT, answers)) == level


@pytest.mark.parametrize("status", [AssessmentStatus.SUBMITTED, AssessmentStatus.IN_PROGRESS])
def test_unreviewed_assessment_gives_zero(app, status):
    control = _control("C", CsfFunction.PROTECT)
    _assess(control, "yyy", status=status)

    assert deoe_level(control) == 0


def test_standard_mode_assessment_gives_zero(app):
    control = _control("C", CsfFunction.PROTECT)
    _assess(control, "yyy", mode=AssessmentMode.STANDARD)

    assert deoe_level(control) == 0


def test_no_assessment_gives_zero(app):
    assert deoe_level(_control("C", CsfFunction.PROTECT)) == 0


def test_newest_reviewed_assessment_wins(app):
    control = _control("C", CsfFunction.PROTECT)
    now = datetime.now(UTC)
    _assess(control, "yyy", reviewed_at=now - timedelta(days=30))
    _assess(control, "yyn", reviewed_at=now)

    assert deoe_level(control) == 1


def test_strongest_control_per_axis(app):
    weak = _assessed("Weak", CsfFunction.PROTECT, "yyn")
    strong = _assessed("Strong", CsfFunction.DETECT, "yyy")
    respond = _assessed("Respond", CsfFunction.RESPOND, "yyn")

    effect = control_effect([weak, strong, respond])

    assert effect.applies
    assert (effect.likelihood_reduction, effect.likelihood_source) == (2, strong)
    assert (effect.impact_reduction, effect.impact_source) == (1, respond)


@pytest.mark.parametrize(
    ("function", "axis"),
    [
        (CsfFunction.GOVERN, "likelihood"),
        (CsfFunction.IDENTIFY, "likelihood"),
        (CsfFunction.PROTECT, "likelihood"),
        (CsfFunction.DETECT, "likelihood"),
        (CsfFunction.RESPOND, "impact"),
        (CsfFunction.RECOVER, "impact"),
    ],
)
def test_function_routes_to_axis(app, function, axis):
    effect = control_effect([_assessed("C", function, "yyy")])

    assert getattr(effect, f"{axis}_reduction") == 2
    other = "impact" if axis == "likelihood" else "likelihood"
    assert getattr(effect, f"{other}_reduction") == 0


def test_controls_without_function_are_ignored(app):
    effect = control_effect([_assessed("C", None, "yyy")])

    assert not effect.applies
    assert (effect.likelihood_reduction, effect.impact_reduction) == (0, 0)


def test_function_without_reviewed_assessment_still_applies(app):
    control = _control("C", CsfFunction.PROTECT)

    effect = control_effect([control])

    assert effect.applies
    assert (effect.likelihood_reduction, effect.likelihood_source) == (0, control)


@pytest.mark.parametrize(("inherent", "reduction", "residual"), [(5, 2, 3), (3, 1, 2), (2, 2, 1), (1, 2, 1), (1, 0, 1)])
def test_apply_reduction_never_below_one(inherent, reduction, residual):
    assert apply_reduction(inherent, reduction) == residual


# ---------------------------------------------------------------------------
# Task 3: importer reads ``function``
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("raw", ["protect", "Protect", " PROTECT "])
def test_import_sets_function_case_insensitively(app, raw):
    from scaffold.apps.csa.services import import_controls_from_mapping

    stats = import_controls_from_mapping({"controls": [{"id": "X 1.1", "section": "Firewalling", "function": raw}]})

    assert stats.errors == []
    assert Control.query.one().function is CsfFunction.PROTECT


def test_import_unknown_function_is_an_entry_error(app):
    from scaffold.apps.csa.services import import_controls_from_mapping

    stats = import_controls_from_mapping(
        {
            "controls": [
                {"id": "X 1.1", "section": "Firewalling", "function": "prevent"},
                {"id": "X 1.2", "section": "Backups", "function": "recover"},
            ]
        }
    )

    assert len(stats.errors) == 1 and "prevent" in stats.errors[0]
    assert [(c.domain, c.function) for c in Control.query.all()] == [("Backups", CsfFunction.RECOVER)]


def test_reimport_without_function_keeps_stored_value(app):
    from scaffold.apps.csa.services import import_controls_from_mapping

    import_controls_from_mapping({"controls": [{"id": "X 1.1", "section": "Firewalling", "function": "protect"}]})
    stats = import_controls_from_mapping({"controls": [{"id": "X 1.1", "section": "Firewalling"}]})

    assert Control.query.one().function is CsfFunction.PROTECT
    assert stats.changed_function_ids == set()


def test_reimport_with_new_function_overwrites_and_reports_change(app):
    from scaffold.apps.csa.services import import_controls_from_mapping

    import_controls_from_mapping({"controls": [{"id": "X 1.1", "section": "Firewalling", "function": "protect"}]})
    stats = import_controls_from_mapping({"controls": [{"id": "X 1.1", "section": "Firewalling", "function": "detect"}]})

    control = Control.query.one()
    assert control.function is CsfFunction.DETECT
    assert stats.changed_function_ids == {control.id}


def test_nist_text_function_line_is_parsed():
    from scaffold.apps.csa.services import parse_nist_text

    payload = parse_nist_text(
        "framework test\nid NIST.SP.800-53r5 IR-4\nsection Incident Handling\n"
        "- Handle incidents.\ndomain IR Incident Response\nfunction Respond\nbaselines\n"
    )

    assert payload["controls"][0]["function"] == "Respond"
    assert payload["controls"][0]["description"] == "Handle incidents."


# ---------------------------------------------------------------------------
# Task 4: bundled datasets carry a function for every control
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("dataset", ["iso", "nist"])
def test_builtin_dataset_sets_function_on_every_control(app, dataset):
    from scaffold.apps.csa.services import import_controls_from_builtin

    stats = import_controls_from_builtin(dataset)

    assert stats.errors == []
    assert stats.created > 0
    assert Control.query.filter(Control.function.is_(None)).count() == 0


# ---------------------------------------------------------------------------
# Task 5: admin function field and column
# ---------------------------------------------------------------------------


def _user(email: str, *role_names: str):
    from scaffold.apps.identity.models import Role, User, UserStatus

    user = User()
    user.email = email
    user.status = UserStatus.ACTIVE
    user.set_password("Password123!")
    for name in role_names:
        role = Role.query.filter_by(name=name).first()
        if role is None:
            role = Role()
            role.name = name
            db.session.add(role)
        user.roles.append(role)
    db.session.add(user)
    db.session.commit()
    return user


def _sign_in(client, user) -> None:
    with client.session_transaction() as sess:
        sess["_user_id"] = user.get_id()
        sess["_fresh"] = True
        sess["login_time"] = datetime.now(UTC).isoformat()


@pytest.fixture
def admin_client(app, client):
    _sign_in(client, _user("admin@example.com", "admin"))
    return client


def test_admin_create_control_with_function(app, admin_client):
    response = admin_client.post(
        "/admin/controls/create", data={"code": "9.9", "name": "Backups", "function": "recover"}
    )

    assert response.status_code == 302
    assert Control.query.filter_by(domain="Backups").one().function is CsfFunction.RECOVER


def test_admin_edit_form_shows_current_function(app, admin_client):
    control = _control("Firewalling", CsfFunction.PROTECT)

    page = admin_client.get(f"/admin/controls/{control.id}/edit").get_data(as_text=True)

    assert 'name="function"' in page
    assert '<option selected value="protect">' in page or 'value="protect" selected' in page


@pytest.mark.parametrize(("posted", "expected"), [("detect", CsfFunction.DETECT), ("", None)])
def test_admin_update_sets_or_clears_function(app, admin_client, posted, expected):
    control = _control("Firewalling", CsfFunction.PROTECT)

    admin_client.post(
        f"/admin/controls/{control.id}/update",
        data={"control_id": control.id, "name": "Firewalling", "code": "Firewalling", "function": posted},
    )

    db.session.expire_all()
    assert db.session.get(Control, control.id).function is expected


def test_admin_control_list_shows_function_badge(app, admin_client):
    _control("Firewalling", CsfFunction.PROTECT)
    _control("Unclassified")

    page = admin_client.get("/admin/controls").get_data(as_text=True)

    assert ">Function<" in page
    assert 'title="Protect">PR<' in page
