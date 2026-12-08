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
            "scaffold.apps.risk.api",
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


# ---------------------------------------------------------------------------
# Task 6: threat scenario computed residual, end to end
# ---------------------------------------------------------------------------


def _threat_model_with_asset():
    from scaffold.apps.threat.models import AssetType, ThreatModel, ThreatModelAsset

    model = ThreatModel(title="TM", description="d", scope="s")
    db.session.add(model)
    db.session.flush()
    asset = ThreatModelAsset(threat_model_id=model.id, name="API", asset_type=AssetType.COMPONENT)
    db.session.add(asset)
    db.session.commit()
    return model, asset


def _scenario_form(asset, controls, **overrides) -> dict:
    data = {
        "stride_category": "spoofing",
        "title": "Credential stuffing",
        "likelihood": "4",
        "impact_score": "4",
        "impact_areas": ["operational"],
        "treatment": "mitigate",
        "status": "identified",
        "asset_ids": [str(asset.id)],
        "csa_control_ids": [str(c.id) for c in controls],
    }
    data.update(overrides)
    return data


def _only_scenario():
    from scaffold.apps.threat.models import ThreatScenario

    db.session.expire_all()
    return ThreatScenario.query.one()


def test_threat_create_computes_residual_and_syncs_risk(app, admin_client):
    from scaffold.apps.risk.models import RiskChance, RiskImpact

    model, asset = _threat_model_with_asset()
    protect = _assessed("MFA", CsfFunction.PROTECT, "yyy")

    response = admin_client.post(
        f"/threat/{model.id}/scenarios/new",
        data=_scenario_form(asset, [protect], residual_likelihood="4", residual_impact="4"),
    )

    assert response.status_code == 302
    scenario = _only_scenario()
    # Posted residual values are ignored: likelihood 4 - 2 = 2, impact unchanged.
    assert (scenario.residual_likelihood, scenario.residual_impact) == (2, 4)
    assert scenario.residual_risk_score == 8
    assert scenario.linked_risk.residual_chance is RiskChance.UNLIKELY
    assert scenario.linked_risk.residual_impact is RiskImpact.MAJOR


def test_threat_respond_control_lowers_impact_only(app, admin_client):
    model, asset = _threat_model_with_asset()
    respond = _assessed("Incident handling", CsfFunction.RESPOND, "yyn")

    admin_client.post(f"/threat/{model.id}/scenarios/new", data=_scenario_form(asset, [respond]))

    scenario = _only_scenario()
    assert (scenario.residual_likelihood, scenario.residual_impact) == (4, 3)


def test_threat_residual_floor_is_one(app, admin_client):
    model, asset = _threat_model_with_asset()
    protect = _assessed("MFA", CsfFunction.PROTECT, "yyy")

    admin_client.post(f"/threat/{model.id}/scenarios/new", data=_scenario_form(asset, [protect], likelihood="2"))

    assert _only_scenario().residual_likelihood == 1


def test_threat_without_classified_control_keeps_manual_residual(app, admin_client):
    model, asset = _threat_model_with_asset()
    unclassified = _assessed("Legacy", None, "yyy")

    admin_client.post(
        f"/threat/{model.id}/scenarios/new",
        data=_scenario_form(asset, [unclassified], residual_likelihood="3", residual_impact="2"),
    )

    scenario = _only_scenario()
    assert (scenario.residual_likelihood, scenario.residual_impact) == (3, 2)


def test_threat_form_shows_panel_and_disabled_residual(app, admin_client):
    from scaffold.apps.threat.models import ThreatScenario

    model, asset = _threat_model_with_asset()
    protect = _assessed("MFA", CsfFunction.PROTECT, "yyy")
    admin_client.post(f"/threat/{model.id}/scenarios/new", data=_scenario_form(asset, [protect]))
    scenario = ThreatScenario.query.one()

    page = admin_client.get(f"/threat/{model.id}/scenarios/{scenario.id}/edit").get_data(as_text=True)

    assert "data-control-effect" in page
    assert "Residual computed from linked controls" in page
    assert 'disabled id="residual_likelihood"' in page or 'id="residual_likelihood" disabled' in page
    assert 'title="Protect">PR<' in page  # picker badge

    detail = admin_client.get(f"/threat/{model.id}/scenarios/{scenario.id}").get_data(as_text=True)
    assert "data-control-effect" in detail


def test_threat_form_without_classified_control_has_no_panel(app, admin_client):
    model, _ = _threat_model_with_asset()

    page = admin_client.get(f"/threat/{model.id}/scenarios/new").get_data(as_text=True)

    assert "data-control-effect" not in page
    assert "disabled" not in page.split('id="residual_likelihood"')[0][-200:]


def test_threat_removing_last_classified_control_keeps_computed_values(app, admin_client):
    model, asset = _threat_model_with_asset()
    protect = _assessed("MFA", CsfFunction.PROTECT, "yyy")
    unclassified = _assessed("Legacy", None, "yyy")
    admin_client.post(f"/threat/{model.id}/scenarios/new", data=_scenario_form(asset, [protect]))
    scenario = _only_scenario()

    # The residual selects were disabled, so the browser posts no residual fields.
    admin_client.post(
        f"/threat/{model.id}/scenarios/{scenario.id}/edit", data=_scenario_form(asset, [unclassified])
    )

    scenario = _only_scenario()
    assert (scenario.residual_likelihood, scenario.residual_impact) == (2, 4)
    assert "data-control-effect" not in admin_client.get(
        f"/threat/{model.id}/scenarios/{scenario.id}/edit"
    ).get_data(as_text=True)


# ---------------------------------------------------------------------------
# Task 7: standalone risk computed residual (risk form, admin form, API)
# ---------------------------------------------------------------------------


def _component():
    from scaffold.apps.bia.models import Component, ContextScope

    scope = ContextScope(name="Payroll", risk_assessment_human=True)
    db.session.add(scope)
    db.session.flush()
    component = Component(name="Payroll DB", context_scope_id=scope.id)
    db.session.add(component)
    db.session.commit()
    return component


def _risk_form(component, controls, **overrides) -> dict:
    data = {
        "title": "Payroll exposure",
        "description": "Payroll data could leak.",
        "impact": "major",
        "chance": "likely",
        "impact_areas": ["privacy"],
        "component_ids": [str(component.id)],
        "treatment": "mitigate",
        "treatment_plan": "Harden",
        "csa_control_ids": [str(c.id) for c in controls],
    }
    data.update(overrides)
    return data


def _only_risk():
    from scaffold.apps.risk.models import Risk

    db.session.expire_all()
    return Risk.query.one()


def test_risk_form_create_computes_residual(app, admin_client):
    from scaffold.apps.risk.models import RiskChance, RiskImpact

    component = _component()
    protect = _assessed("MFA", CsfFunction.PROTECT, "yyn")

    response = admin_client.post(
        "/risk/new", data=_risk_form(component, [protect], residual_chance="likely", residual_impact="major")
    )

    assert response.status_code == 302
    risk = _only_risk()
    # likely (4) - 1 = possible (3); impact unchanged; posted residuals ignored.
    assert (risk.residual_chance, risk.residual_impact) == (RiskChance.POSSIBLE, RiskImpact.MAJOR)


def test_risk_form_edit_shows_panel_and_badges(app, admin_client):
    component = _component()
    protect = _assessed("MFA", CsfFunction.PROTECT, "yyy")
    admin_client.post("/risk/new", data=_risk_form(component, [protect]))
    risk = _only_risk()

    page = admin_client.get(f"/risk/{risk.id}/edit").get_data(as_text=True)

    assert "data-control-effect" in page
    assert 'title="Protect">PR<' in page
    assert 'disabled id="residual_chance"' in page or 'id="residual_chance" disabled' in page


def test_risk_form_manual_residual_without_classified_control(app, admin_client):
    from scaffold.apps.risk.models import RiskChance

    component = _component()
    legacy = _assessed("Legacy", None, "yyy")

    admin_client.post("/risk/new", data=_risk_form(component, [legacy], residual_chance="rare", residual_impact="minor"))

    assert _only_risk().residual_chance is RiskChance.RARE


def test_risk_form_removing_classified_control_keeps_values(app, admin_client):
    from scaffold.apps.risk.models import RiskChance

    component = _component()
    protect = _assessed("MFA", CsfFunction.PROTECT, "yyy")
    legacy = _assessed("Legacy", None, "yyy")
    admin_client.post("/risk/new", data=_risk_form(component, [protect]))
    risk = _only_risk()

    admin_client.post(f"/risk/{risk.id}/edit", data=_risk_form(component, [legacy]))

    assert _only_risk().residual_chance is RiskChance.UNLIKELY


def test_threat_linked_risk_not_recalculated_from_own_controls(app):
    from scaffold.apps.risk.models import Risk, RiskChance, RiskImpact
    from scaffold.apps.risk.services import apply_control_residual
    from scaffold.apps.threat.models import StrideCategory, ThreatScenario

    model, _ = _threat_model_with_asset()
    risk = Risk(title="R", description="d", impact=RiskImpact.MAJOR, chance=RiskChance.LIKELY)
    risk.controls = [_assessed("MFA", CsfFunction.PROTECT, "yyy")]
    db.session.add(risk)
    db.session.flush()
    db.session.add(
        ThreatScenario(threat_model_id=model.id, title="S", stride_category=StrideCategory.SPOOFING, risk_id=risk.id)
    )
    db.session.commit()

    effect = apply_control_residual(risk)

    assert not effect.applies
    assert risk.residual_chance is None


def test_api_put_cannot_override_computed_residual(app, admin_client):
    from scaffold.apps.risk.models import RiskChance

    component = _component()
    protect = _assessed("MFA", CsfFunction.PROTECT, "yyy")
    admin_client.post("/risk/new", data=_risk_form(component, [protect]))
    risk = _only_risk()

    response = admin_client.put(
        f"/api/risks/{risk.id}",
        json={
            "title": risk.title,
            "description": risk.description,
            "impact": "major",
            "chance": "likely",
            "impact_areas": ["privacy"],
            "component_ids": [component.id],
            "treatment": "mitigate",
            "csa_control_ids": [protect.id],
            "residual_chance": "likely",
        },
    )

    assert response.status_code == 200, response.get_json()
    assert _only_risk().residual_chance is RiskChance.UNLIKELY


@pytest.mark.parametrize("path", ["create", "edit"])
def test_admin_risk_form_computes_residual(app, admin_client, path):
    from scaffold.apps.risk.models import RiskChance

    component = _component()
    protect = _assessed("MFA", CsfFunction.PROTECT, "yyy")
    data = _risk_form(component, [protect])
    if path == "create":
        admin_client.post("/admin/risks/create", data=data)
    else:
        legacy = _assessed("Legacy", None, "yyy")
        admin_client.post("/admin/risks/create", data=_risk_form(component, [legacy]))
        admin_client.post(f"/admin/risks/{_only_risk().id}", data=data)

    assert _only_risk().residual_chance is RiskChance.UNLIKELY


# ---------------------------------------------------------------------------
# Task 8: recalculation trigger (CSA review, function edit, import)
# ---------------------------------------------------------------------------


def _scenario_with_control(admin_client, control, **form):
    model, asset = _threat_model_with_asset()
    admin_client.post(f"/threat/{model.id}/scenarios/new", data=_scenario_form(asset, [control], **form))
    return _only_scenario()


def _recalc_events(entity_type: str):
    return AuditLog.query.filter_by(event_type="residual_recalculated_from_controls", target_type=entity_type).all()


def test_approving_deoe_assessment_recalculates_scenario_and_risk(app, admin_client):
    from scaffold.apps.risk.models import RiskChance

    control = _control("MFA", CsfFunction.PROTECT)
    scenario = _scenario_with_control(admin_client, control)
    assert scenario.residual_likelihood == 4  # no reviewed assessment yet
    pending = _assess(control, "yyy", status=AssessmentStatus.SUBMITTED)

    response = admin_client.post(
        f"/csa/assessments/{pending.id}", data={"review_action": "approve", "comment": "ok"}
    )

    assert response.status_code == 302
    scenario = _only_scenario()
    assert db.session.get(Assessment, pending.id).status is AssessmentStatus.REVIEWED
    assert scenario.residual_likelihood == 2
    assert scenario.linked_risk.residual_chance is RiskChance.UNLIKELY
    (event,) = _recalc_events("threat_scenario")
    assert event.payload["trigger"] == {"assessment_id": pending.id}


def test_approving_standard_assessment_changes_nothing(app, admin_client):
    control = _control("MFA", CsfFunction.PROTECT)
    _scenario_with_control(admin_client, control)
    pending = _assess(control, "yyy", status=AssessmentStatus.SUBMITTED, mode=AssessmentMode.STANDARD)

    admin_client.post(f"/csa/assessments/{pending.id}", data={"review_action": "approve", "comment": "ok"})

    assert _only_scenario().residual_likelihood == 4
    assert _recalc_events("threat_scenario") == []


def test_recalculation_resets_risk_owner_approval(app, admin_client):
    from scaffold.apps.risk.models import RiskApprovalStatus
    from scaffold.apps.risk.services import recalculate_residuals_for_controls

    component = _component()
    control = _assessed("MFA", CsfFunction.PROTECT, "yyn")
    admin_client.post("/risk/new", data=_risk_form(component, [control]))
    risk = _only_risk()
    risk.approval_status = RiskApprovalStatus.APPROVED
    db.session.commit()
    _assess(control, "yyy")

    assert recalculate_residuals_for_controls([control.id], trigger={"assessment_id": 0}) == 1
    db.session.commit()

    risk = _only_risk()
    assert risk.approval_status is None
    (event,) = _recalc_events("risk")
    assert event.payload["before"] == ["possible", "major"] and event.payload["after"] == ["unlikely", "major"]


def test_recalculation_skips_archived_scenarios_and_closed_risks(app, admin_client):
    from scaffold.apps.risk.services import recalculate_residuals_for_controls

    component = _component()
    control = _control("MFA", CsfFunction.PROTECT)
    scenario = _scenario_with_control(admin_client, control)
    scenario.is_archived = True
    admin_client.post("/risk/new", data=_risk_form(component, [control], title="Standalone"))
    from scaffold.apps.risk.models import Risk

    standalone = Risk.query.filter_by(title="Standalone").one()
    standalone.closed_at = datetime.now(UTC)
    db.session.commit()
    _assess(control, "yyy")

    assert recalculate_residuals_for_controls([control.id], trigger={"assessment_id": 0}) == 0


def _delete_assessment(admin_client, assessment_id: int) -> None:
    response = admin_client.post(f"/csa/assessments/{assessment_id}/delete")
    assert response.status_code == 302
    db.session.expire_all()
    assert db.session.get(Assessment, assessment_id) is None


def test_deleting_assessments_falls_back_to_older_then_inherent(app, admin_client):
    from scaffold.apps.risk.models import RiskChance

    control = _control("MFA", CsfFunction.PROTECT)
    older_id = _assess(control, "yyn").id
    newest_id = _assess(control, "yyy").id
    scenario = _scenario_with_control(admin_client, control)
    assert scenario.residual_likelihood == 2

    _delete_assessment(admin_client, newest_id)
    assert _only_scenario().residual_likelihood == 3

    _delete_assessment(admin_client, older_id)
    scenario = _only_scenario()
    assert scenario.residual_likelihood == scenario.likelihood == 4
    assert scenario.residual_risk_score == scenario.risk_score
    assert scenario.linked_risk.residual_chance is RiskChance.LIKELY
    triggers = [event.payload["trigger"] for event in _recalc_events("threat_scenario")]
    assert triggers == [{"deleted_assessment_id": newest_id}, {"deleted_assessment_id": older_id}]


def test_deleting_assessment_restores_standalone_risk_and_resets_approval(app, admin_client):
    from scaffold.apps.risk.models import RiskApprovalStatus

    control = _control("MFA", CsfFunction.PROTECT)
    assessment_id = _assess(control, "yyy").id
    admin_client.post("/risk/new", data=_risk_form(_component(), [control]))
    risk = _only_risk()
    assert risk.residual_chance is not risk.chance
    risk.approval_status = RiskApprovalStatus.APPROVED
    db.session.commit()

    _delete_assessment(admin_client, assessment_id)

    risk = _only_risk()
    assert risk.residual_chance is risk.chance
    assert risk.approval_status is None
    (event,) = _recalc_events("risk")
    assert event.payload["trigger"] == {"deleted_assessment_id": assessment_id}


@pytest.mark.parametrize(
    "other",
    [{"mode": AssessmentMode.STANDARD}, {"status": AssessmentStatus.SUBMITTED}],
    ids=["standard", "not-reviewed"],
)
def test_deleting_other_assessment_changes_no_residual(app, admin_client, other):
    control = _assessed("MFA", CsfFunction.PROTECT, "yyy")
    other_id = _assess(control, "yyy", **other).id
    _scenario_with_control(admin_client, control)

    _delete_assessment(admin_client, other_id)

    assert _only_scenario().residual_likelihood == 2
    assert _recalc_events("threat_scenario") == []


@pytest.mark.parametrize("action", ["review", "delete"])
def test_recalculation_keeps_manually_closed_linked_risk_closed(app, admin_client, action):
    control = _control("MFA", CsfFunction.PROTECT)
    status = AssessmentStatus.SUBMITTED if action == "review" else AssessmentStatus.REVIEWED
    assessment_id = _assess(control, "yyy", status=status).id
    scenario = _scenario_with_control(admin_client, control)
    before = scenario.residual_likelihood
    risk = scenario.linked_risk
    risk.closed_at = datetime.now(UTC)
    risk_chance = risk.residual_chance
    db.session.commit()

    if action == "review":
        admin_client.post(f"/csa/assessments/{assessment_id}", data={"review_action": "approve", "comment": "ok"})
    else:
        _delete_assessment(admin_client, assessment_id)

    db.session.expire_all()
    scenario = _only_scenario()
    assert scenario.residual_likelihood != before
    assert scenario.linked_risk.closed_at is not None
    assert scenario.linked_risk.residual_chance is risk_chance


def test_admin_function_edit_recalculates(app, admin_client):
    control = _assessed("MFA", None, "yyy")
    scenario = _scenario_with_control(admin_client, control, residual_likelihood="4", residual_impact="4")
    assert scenario.residual_likelihood == 4  # manual

    admin_client.post(
        f"/admin/controls/{control.id}/update",
        data={"control_id": control.id, "name": "MFA", "code": "MFA", "function": "protect"},
    )

    assert _only_scenario().residual_likelihood == 2
    (event,) = _recalc_events("threat_scenario")
    assert event.payload["trigger"] == {"control_id": control.id}


def _clear_function(admin_client, control) -> None:
    response = admin_client.post(
        f"/admin/controls/{control.id}/update",
        data={"control_id": control.id, "name": control.domain, "code": control.section, "function": ""},
    )
    assert response.status_code == 302
    db.session.expire_all()
    assert db.session.get(Control, control.id).function is None


@pytest.mark.parametrize(("with_other", "expected"), [(False, 4), (True, 3)], ids=["only-control", "other-control"])
def test_clearing_function_updates_scenario_and_risk(app, admin_client, with_other, expected):
    control = _assessed("MFA", CsfFunction.PROTECT, "yyy")
    scenario = _scenario_with_control(admin_client, control)
    if with_other:
        scenario.controls.append(_assessed("Logging", CsfFunction.DETECT, "yyn"))
        db.session.commit()
    assert scenario.residual_likelihood == 2

    _clear_function(admin_client, control)

    scenario = _only_scenario()
    assert (scenario.residual_likelihood, scenario.residual_impact) == (expected, scenario.impact_score)
    assert scenario.residual_risk_score == expected * scenario.impact_score
    assert scenario.linked_risk.residual_score() == scenario.residual_risk_score
    (event,) = _recalc_events("threat_scenario")
    assert event.payload["trigger"] == {"control_id": control.id}


@pytest.mark.parametrize(
    ("with_other", "expected"), [(False, "likely"), (True, "possible")], ids=["only-control", "other-control"]
)
def test_clearing_function_updates_standalone_risk(app, admin_client, with_other, expected):
    control = _assessed("MFA", CsfFunction.PROTECT, "yyy")
    controls = [control, _assessed("Logging", CsfFunction.DETECT, "yyn")] if with_other else [control]
    admin_client.post("/risk/new", data=_risk_form(_component(), controls))
    assert _only_risk().residual_chance.value == "unlikely"

    _clear_function(admin_client, control)

    risk = _only_risk()
    assert (risk.residual_chance.value, risk.residual_impact) == (expected, risk.impact)


def test_editing_control_without_function_keeps_manual_residual(app, admin_client):
    control = _assessed("MFA", None, "yyy")
    _scenario_with_control(admin_client, control, residual_likelihood="2", residual_impact="1")

    _clear_function(admin_client, control)  # was already blank

    scenario = _only_scenario()
    assert (scenario.residual_likelihood, scenario.residual_impact) == (2, 1)
    assert _recalc_events("threat_scenario") == []


def _run_repair(app) -> str:
    result = app.test_cli_runner().invoke(args=["recalculate-residuals"])
    assert result.exit_code == 0, result.output
    db.session.rollback()  # only look at what the command committed
    return result.output


def _delete_all_assessments_without_recalculating() -> None:
    """Leave residuals stale, as deleting an assessment did before decision 20261207-1101."""

    for assessment in Assessment.query.all():
        db.session.delete(assessment)
    db.session.commit()


def test_repair_command_corrects_stale_residuals_once(app, admin_client):
    control = _assessed("MFA", CsfFunction.PROTECT, "yyy")
    _scenario_with_control(admin_client, control)
    admin_client.post("/risk/new", data=_risk_form(_component(), [control], title="Standalone"))
    _delete_all_assessments_without_recalculating()
    assert _only_scenario().residual_likelihood == 2

    assert "Recalculated residuals: 2 record(s) changed." in _run_repair(app)
    assert "Recalculated residuals: 0 record(s) changed." in _run_repair(app)

    from scaffold.apps.risk.models import Risk

    scenario = _only_scenario()
    assert scenario.residual_likelihood == 4
    assert scenario.linked_risk.residual_chance.value == "likely"
    assert Risk.query.filter_by(title="Standalone").one().residual_chance.value == "likely"
    for entity_type in ("threat_scenario", "risk"):
        (event,) = _recalc_events(entity_type)
        assert event.payload["trigger"] == {"command": "recalculate-residuals"}


def test_repair_command_keeps_manual_residual(app, admin_client):
    _scenario_with_control(admin_client, _control("Policy"), residual_likelihood="2", residual_impact="1")
    _control("MFA", CsfFunction.PROTECT)

    assert "0 record(s) changed" in _run_repair(app)

    scenario = _only_scenario()
    assert (scenario.residual_likelihood, scenario.residual_impact) == (2, 1)


def test_repair_command_keeps_manually_closed_risk_closed(app, admin_client):
    scenario = _scenario_with_control(admin_client, _assessed("MFA", CsfFunction.PROTECT, "yyy"))
    scenario.linked_risk.closed_at = datetime.now(UTC)
    db.session.commit()
    _delete_all_assessments_without_recalculating()

    assert "1 record(s) changed" in _run_repair(app)

    scenario = _only_scenario()
    assert scenario.residual_likelihood == 4
    assert scenario.linked_risk.closed_at is not None


def test_import_with_changed_function_recalculates(app, admin_client):
    import io
    import json

    control = _assessed("MFA", None, "yyy")
    _scenario_with_control(admin_client, control, residual_likelihood="4", residual_impact="4")
    payload = {"controls": [{"id": "MFA", "section": "MFA", "function": "protect"}]}

    admin_client.post(
        "/admin/controls",
        data={"data_file": (io.BytesIO(json.dumps(payload).encode()), "controls.json")},
        content_type="multipart/form-data",
    )

    assert db.session.get(Control, control.id).function is CsfFunction.PROTECT
    assert _only_scenario().residual_likelihood == 2
    (event,) = _recalc_events("threat_scenario")
    assert event.payload["trigger"] == {"control_import": "file"}
