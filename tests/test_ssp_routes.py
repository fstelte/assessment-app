"""Tests for the System Security Plan module."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime

import pytest

from scaffold.apps.bia.models import Component, ContextScope, Consequences
from scaffold.apps.csa.models import Control
from scaffold.apps.identity.models import User, UserStatus
from scaffold.apps.ssp.models import SSPlan, SSPControlEntry, SSPInterconnection
from scaffold.apps.ssp.services import derive_fips_rating
from scaffold.extensions import db

_PASSWORD = "Password123!"


@pytest.fixture
def app(app):
    """Extend the base app fixture to include the SSP module."""
    return app


@pytest.fixture
def ssp_app():
    from scaffold.config import Settings
    from scaffold import create_app

    settings = Settings(
        secret_key="test-secret",
        database_url="sqlite:///:memory:",
        session_cookie_secure=False,
        session_cookie_httponly=True,
        session_cookie_samesite="Lax",
        app_modules=[
            "scaffold.apps.auth.routes",
            "scaffold.apps.bia",
            "scaffold.apps.csa",
            "scaffold.apps.dpia",
            "scaffold.apps.risk.api",
            "scaffold.apps.risk.routes",
            "scaffold.apps.threat",
            "scaffold.apps.template",
            "scaffold.apps.ssp",
        ],
        password_login_enabled=True,
    )
    app = create_app(settings)
    app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)

    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def ssp_client(ssp_app):
    return ssp_app.test_client()


@pytest.fixture
def logged_in_user(ssp_app, ssp_client):
    with ssp_app.app_context():
        user = User()
        user.email = "ssp-user@example.com"
        user.status = UserStatus.ACTIVE
        user.set_password(_PASSWORD)
        db.session.add(user)
        db.session.commit()

        token = user.get_id()

    # Password login forces MFA enrolment, so authenticate the session directly
    # (same approach as the ``login`` fixture in conftest.py).
    with ssp_client.session_transaction() as sess:
        sess["_user_id"] = token
        sess["_fresh"] = True
        sess["login_time"] = datetime.now(UTC).isoformat()
    return ssp_client


@pytest.fixture
def scope_with_ssp(ssp_app, logged_in_user):
    """Create a ContextScope and an SSP for it, return (scope_id, ssp_id)."""
    with ssp_app.app_context():
        scope = ContextScope(
            name="Test System",
            abbreviation="TST",
            operational_status="operational",
        )
        db.session.add(scope)
        db.session.commit()
        scope_id = scope.id

    resp = logged_in_user.post(f"/ssp/create/{scope_id}", follow_redirects=False)
    assert resp.status_code == 302

    with ssp_app.app_context():
        ssp = SSPlan.query.filter_by(context_scope_id=scope_id).first()
        assert ssp is not None
        return scope_id, ssp.id


# ---------------------------------------------------------------------------
# Unit tests — derive_fips_rating
# ---------------------------------------------------------------------------


class _FakeConsequence:
    def __init__(self, security_property, worstcase):
        self.security_property = security_property
        self.consequence_worstcase = worstcase


def test_derive_fips_rating_defaults_to_low():
    result = derive_fips_rating([])
    assert result == {"confidentiality": "low", "integrity": "low", "availability": "low"}


def test_derive_fips_rating_maps_moderate():
    conseqs = [
        _FakeConsequence("Confidentiality", "Moderate"),
        _FakeConsequence("Integrity", "Low"),
        _FakeConsequence("Availability", "Significant"),
    ]
    result = derive_fips_rating(conseqs)
    assert result["confidentiality"] == "moderate"
    assert result["integrity"] == "low"
    assert result["availability"] == "high"


def test_derive_fips_rating_returns_highest():
    """When multiple records exist for a property the highest rating wins."""
    conseqs = [
        _FakeConsequence("Confidentiality", "Low"),
        _FakeConsequence("Confidentiality", "Severe"),
    ]
    result = derive_fips_rating(conseqs)
    assert result["confidentiality"] == "high"


def test_derive_fips_rating_unknown_scale_ignored():
    conseqs = [_FakeConsequence("Confidentiality", "Unknown value")]
    result = derive_fips_rating(conseqs)
    assert result["confidentiality"] == "low"


# ---------------------------------------------------------------------------
# Integration tests
# ---------------------------------------------------------------------------


def test_ssp_index_requires_login(ssp_client):
    resp = ssp_client.get("/ssp/", follow_redirects=False)
    assert resp.status_code in (302, 401)


def test_ssp_index_renders(logged_in_user):
    resp = logged_in_user.get("/ssp/")
    assert resp.status_code == 200
    assert b"System Security Plan" in resp.data


def test_ssp_create_for_scope(ssp_app, logged_in_user):
    with ssp_app.app_context():
        scope = ContextScope(name="New System")
        db.session.add(scope)
        db.session.commit()
        scope_id = scope.id

    resp = logged_in_user.post(f"/ssp/create/{scope_id}", follow_redirects=True)
    assert resp.status_code == 200

    with ssp_app.app_context():
        ssp = SSPlan.query.filter_by(context_scope_id=scope_id).first()
        assert ssp is not None


def test_ssp_create_duplicate_redirects(ssp_app, scope_with_ssp, logged_in_user):
    scope_id, ssp_id = scope_with_ssp
    resp = logged_in_user.post(f"/ssp/create/{scope_id}", follow_redirects=True)
    assert resp.status_code == 200
    # Only one SSP should exist
    with ssp_app.app_context():
        count = SSPlan.query.filter_by(context_scope_id=scope_id).count()
        assert count == 1


def test_ssp_view_renders_sections(ssp_app, scope_with_ssp, logged_in_user):
    scope_id, ssp_id = scope_with_ssp
    resp = logged_in_user.get(f"/ssp/{ssp_id}")
    assert resp.status_code == 200
    # Key section headings should be present
    for heading in [b"System Identification", b"System Owner", b"Impact Categorization", b"Security Controls"]:
        assert heading in resp.data, f"Expected section heading '{heading}' not found in SSP view"


def test_ssp_edit_get(ssp_app, scope_with_ssp, logged_in_user):
    _, ssp_id = scope_with_ssp
    resp = logged_in_user.get(f"/ssp/{ssp_id}/edit")
    assert resp.status_code == 200
    assert b'name="authorization_boundary"' in resp.data


def test_ssp_edit_post(ssp_app, scope_with_ssp, logged_in_user):
    """Regression: the edit page renders no FIPS override fields, and saving must still persist.

    The form used to declare three unrendered FIPS selects, so every real POST failed
    validation silently (decision 20261118-1450).
    """
    _, ssp_id = scope_with_ssp
    resp = logged_in_user.post(
        f"/ssp/{ssp_id}/edit",
        data={
            "authorization_boundary": "Internal network only",
            "plan_completion_date": "2026-12-31",
            "plan_approval_date": "",
            "monitoring_kpis_kris": "Patch latency",
            "monitoring_frequency_id": "0",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith(f"/ssp/{ssp_id}")
    with ssp_app.app_context():
        ssp = db.session.get(SSPlan, ssp_id)
        assert ssp.authorization_boundary == "Internal network only"
        assert ssp.monitoring_kpis_kris == "Patch latency"


# --- Option lists, ADR register and monitoring wording (Task 5) --------------


def _options(ssp_app, *specs):
    """Create SSPOption rows from (kind, name, is_active) tuples; return {name: id}."""
    from scaffold.apps.ssp.models import SSPOption, SSPOptionKind

    with ssp_app.app_context():
        rows = [SSPOption(kind=SSPOptionKind(kind), name=name, is_active=active) for kind, name, active in specs]
        db.session.add_all(rows)
        db.session.commit()
        return {row.name: row.id for row in rows}


def _edit(client, ssp_id, **data):
    payload = {"authorization_boundary": "", "monitoring_frequency_id": "0"}
    payload.update(data)
    return client.post(f"/ssp/{ssp_id}/edit", data=payload)


def test_laws_and_frequency_are_selected_from_lists(ssp_app, scope_with_ssp, logged_in_user):
    _, ssp_id = scope_with_ssp
    ids = _options(
        ssp_app,
        ("law_regulation", "NIS2", True),
        ("law_regulation", "AVG", True),
        ("monitoring_frequency", "Monthly", True),
    )

    resp = _edit(
        logged_in_user, ssp_id,
        laws_option_ids=[str(ids["NIS2"]), str(ids["AVG"])],
        monitoring_frequency_id=str(ids["Monthly"]),
    )
    assert resp.status_code == 302

    with ssp_app.app_context():
        ssp = db.session.get(SSPlan, ssp_id)
        assert [o.name for o in ssp.laws_regulations_options] == ["AVG", "NIS2"]
        assert ssp.monitoring_frequency_option.name == "Monthly"
    view = logged_in_user.get(f"/ssp/{ssp_id}").get_data(as_text=True)
    assert ">AVG</li>" in view and ">NIS2</li>" in view and "<dd>Monthly</dd>" in view
    export = logged_in_user.get(f"/ssp/{ssp_id}/export/pdf").get_data(as_text=True)
    assert "<li>AVG</li>" in export and "Monthly" in export


def test_inactive_linked_option_survives_save_and_is_marked_in_form(ssp_app, scope_with_ssp, logged_in_user):
    from scaffold.apps.ssp.models import SSPOption

    _, ssp_id = scope_with_ssp
    ids = _options(
        ssp_app,
        ("law_regulation", "Old law", True),
        ("law_regulation", "Retired law", False),
        ("monitoring_frequency", "Yearly", True),
    )
    _edit(logged_in_user, ssp_id, laws_option_ids=[str(ids["Old law"])], monitoring_frequency_id=str(ids["Yearly"]))
    with ssp_app.app_context():
        for name in ("Old law", "Yearly"):
            SSPOption.query.filter_by(name=name).one().is_active = False
        db.session.commit()

    form_page = logged_in_user.get(f"/ssp/{ssp_id}/edit").get_data(as_text=True)
    assert "Old law (inactive)" in form_page and "Yearly (inactive)" in form_page
    assert "Retired law" not in form_page

    _edit(logged_in_user, ssp_id, laws_option_ids=[str(ids["Old law"])], monitoring_frequency_id=str(ids["Yearly"]))
    with ssp_app.app_context():
        ssp = db.session.get(SSPlan, ssp_id)
        assert [o.name for o in ssp.laws_regulations_options] == ["Old law"]
        assert ssp.monitoring_frequency_option.name == "Yearly"
    view = logged_in_user.get(f"/ssp/{ssp_id}").get_data(as_text=True)
    assert "(inactive)" not in view

    # An inactive option that this SSP does not use cannot be submitted.
    resp = _edit(logged_in_user, ssp_id, laws_option_ids=[str(ids["Retired law"])])
    assert resp.status_code == 200


def test_adr_register_url_is_validated_and_rendered(ssp_app, scope_with_ssp, logged_in_user):
    _, ssp_id = scope_with_ssp

    resp = _edit(logged_in_user, ssp_id, adr_register_url="javascript:alert(1)")
    assert resp.status_code == 200
    assert b"Enter a full web address" in resp.data

    _edit(logged_in_user, ssp_id, adr_register_url="https://wiki.example.com/adr")
    with ssp_app.app_context():
        assert db.session.get(SSPlan, ssp_id).adr_register_url == "https://wiki.example.com/adr"
    view = logged_in_user.get(f"/ssp/{ssp_id}").get_data(as_text=True)
    assert 'href="https://wiki.example.com/adr" target="_blank" rel="noopener noreferrer"' in view


def test_ssp_updated_audit_contains_selection(ssp_app, scope_with_ssp, logged_in_user):
    from scaffold.models import AuditLog

    _, ssp_id = scope_with_ssp
    ids = _options(ssp_app, ("law_regulation", "BIO", True), ("monitoring_frequency", "Weekly", True))
    _edit(logged_in_user, ssp_id, laws_option_ids=[str(ids["BIO"])], monitoring_frequency_id=str(ids["Weekly"]))

    with ssp_app.app_context():
        event = AuditLog.query.filter_by(event_type="ssp_updated").order_by(AuditLog.id.desc()).first()
        assert event.payload["law_option_ids"] == [ids["BIO"]]
        assert event.payload["monitoring_frequency_id"] == ids["Weekly"]


@pytest.mark.parametrize(
    ("locale", "text"),
    [
        ("en", "Continuous monitoring describes how progress on this System Security Plan is tracked"),
        ("nl", "Continue monitoring beschrijft hoe de voortgang van dit System Security Plan wordt gevolgd"),
    ],
)
def test_monitoring_intro_on_edit_view_and_export(ssp_app, scope_with_ssp, logged_in_user, locale, text):
    _, ssp_id = scope_with_ssp

    for url in (f"/ssp/{ssp_id}/edit", f"/ssp/{ssp_id}", f"/ssp/{ssp_id}/export/pdf"):
        assert text in logged_in_user.get(url, query_string={"lang": locale}).get_data(as_text=True), url


def test_ssp_add_interconnection(ssp_app, scope_with_ssp, logged_in_user):
    _, ssp_id = scope_with_ssp
    resp = logged_in_user.post(
        f"/ssp/{ssp_id}/interconnections",
        data={
            "system_name": "External HR System",
            "owning_organization": "HR Corp",
            "agreement_type": "mou",
            "data_direction": "bidirectional",
            "security_contact": "sec@hr.example",
            "notes": "",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    with ssp_app.app_context():
        ic = SSPInterconnection.query.filter_by(ssp_id=ssp_id).first()
        assert ic is not None
        assert ic.system_name == "External HR System"


def test_create_reconciles_interconnections_from_interfaces(ssp_app, logged_in_user):
    """Creating an SSP adds a BIA-sourced row per interface (decision 20261118-1455)."""
    with ssp_app.app_context():
        scope = ContextScope(
            name="Iface System",
            interfaces="System A\nSystem B; System C",
        )
        db.session.add(scope)
        db.session.commit()
        scope_id = scope.id

    logged_in_user.post(f"/ssp/create/{scope_id}", follow_redirects=True)

    with ssp_app.app_context():
        ssp = SSPlan.query.filter_by(context_scope_id=scope_id).first()
        assert ssp is not None
        assert {(ic.system_name, ic.source.value) for ic in ssp.interconnections} == {
            ("System A", "bia"),
            ("System B", "bia"),
            ("System C", "bia"),
        }


# --- Interconnection reconcile (Task 3; decisions 20261118-1455, -1530) -------


def _ssp_with_interfaces(ssp_app, logged_in_user, interfaces, manual=()):
    """Create a scope + SSP (via the route) and optional manual rows; return (scope_id, ssp_id)."""
    with ssp_app.app_context():
        scope = ContextScope(name="Reconcile System", interfaces=interfaces)
        db.session.add(scope)
        db.session.commit()
        scope_id = scope.id
    logged_in_user.post(f"/ssp/create/{scope_id}")
    with ssp_app.app_context():
        ssp = SSPlan.query.filter_by(context_scope_id=scope_id).one()
        for name in manual:
            db.session.add(SSPInterconnection(ssp_id=ssp.id, system_name=name, sort_order=99))
        db.session.commit()
        return scope_id, ssp.id


def _rows(ssp_app, ssp_id):
    with ssp_app.app_context():
        return sorted(
            (ic.system_name, ic.source.value)
            for ic in SSPInterconnection.query.filter_by(ssp_id=ssp_id).all()
        )


def _set_interfaces(ssp_app, scope_id, interfaces):
    with ssp_app.app_context():
        db.session.get(ContextScope, scope_id).interfaces = interfaces
        db.session.commit()


def test_view_adds_new_bia_interfaces_without_duplicates(ssp_app, logged_in_user):
    scope_id, ssp_id = _ssp_with_interfaces(ssp_app, logged_in_user, "A; B")
    _set_interfaces(ssp_app, scope_id, "A; B\nC")

    assert logged_in_user.get(f"/ssp/{ssp_id}").status_code == 200
    assert logged_in_user.get(f"/ssp/{ssp_id}").status_code == 200

    assert _rows(ssp_app, ssp_id) == [("A", "bia"), ("B", "bia"), ("C", "bia")]


def test_normalised_names_match(ssp_app, logged_in_user):
    scope_id, ssp_id = _ssp_with_interfaces(ssp_app, logged_in_user, "A B")
    _set_interfaces(ssp_app, scope_id, "  a   b ;A B")

    logged_in_user.get(f"/ssp/{ssp_id}/interconnections")

    assert _rows(ssp_app, ssp_id) == [("A B", "bia")]


def test_removed_interface_is_flagged_stale_not_deleted(ssp_app, logged_in_user):
    scope_id, ssp_id = _ssp_with_interfaces(ssp_app, logged_in_user, "A; B", manual=["Manual X"])
    _set_interfaces(ssp_app, scope_id, "B")

    page = logged_in_user.get(f"/ssp/{ssp_id}/interconnections").get_data(as_text=True)

    assert _rows(ssp_app, ssp_id) == [("A", "bia"), ("B", "bia"), ("Manual X", "manual")]
    with ssp_app.app_context():
        stale = {ic.system_name: ic.is_stale for ic in SSPInterconnection.query.filter_by(ssp_id=ssp_id)}
    assert stale == {"A": True, "B": False, "Manual X": False}
    assert page.count("No longer in BIA") == 1
    assert "(no longer in BIA)" in logged_in_user.get(f"/ssp/{ssp_id}/export/pdf").get_data(as_text=True)


def test_matching_manual_row_is_adopted_with_its_details(ssp_app, logged_in_user):
    scope_id, ssp_id = _ssp_with_interfaces(ssp_app, logged_in_user, "", manual=["Bank API"])
    with ssp_app.app_context():
        row = SSPInterconnection.query.filter_by(ssp_id=ssp_id).one()
        row.security_contact = "soc@example.com"
        db.session.commit()
    _set_interfaces(ssp_app, scope_id, "bank  api")

    logged_in_user.get(f"/ssp/{ssp_id}")

    with ssp_app.app_context():
        row = SSPInterconnection.query.filter_by(ssp_id=ssp_id).one()
        assert (row.system_name, row.source.value, row.security_contact) == ("Bank API", "bia", "soc@example.com")


def test_bia_row_name_cannot_be_changed(ssp_app, logged_in_user):
    _scope_id, ssp_id = _ssp_with_interfaces(ssp_app, logged_in_user, "HR System")
    with ssp_app.app_context():
        entry_id = SSPInterconnection.query.filter_by(ssp_id=ssp_id).one().id

    page = logged_in_user.get(f"/ssp/{ssp_id}/interconnections/{entry_id}/edit").get_data(as_text=True)
    assert "readonly" in page
    logged_in_user.post(
        f"/ssp/{ssp_id}/interconnections/{entry_id}/edit",
        data={"system_name": "Renamed", "agreement_type": "isa", "data_direction": "incoming", "notes": "n"},
    )

    with ssp_app.app_context():
        entry = db.session.get(SSPInterconnection, entry_id)
        assert entry.system_name == "HR System"
        assert entry.agreement_type.value == "isa"


def test_live_bia_row_cannot_be_deleted_but_stale_and_manual_can(ssp_app, logged_in_user):
    scope_id, ssp_id = _ssp_with_interfaces(ssp_app, logged_in_user, "A; B", manual=["M"])
    with ssp_app.app_context():
        ids = {ic.system_name: ic.id for ic in SSPInterconnection.query.filter_by(ssp_id=ssp_id)}

    logged_in_user.post(f"/ssp/{ssp_id}/interconnections/{ids['A']}/delete")
    assert ("A", "bia") in _rows(ssp_app, ssp_id)

    _set_interfaces(ssp_app, scope_id, "B")
    logged_in_user.post(f"/ssp/{ssp_id}/interconnections/{ids['A']}/delete")
    logged_in_user.post(f"/ssp/{ssp_id}/interconnections/{ids['M']}/delete")
    assert _rows(ssp_app, ssp_id) == [("B", "bia")]


def test_reconcile_writes_audit_event(ssp_app, logged_in_user):
    from scaffold.models import AuditLog

    scope_id, ssp_id = _ssp_with_interfaces(ssp_app, logged_in_user, "", manual=["Kept"])
    _set_interfaces(ssp_app, scope_id, "kept; New")

    logged_in_user.get(f"/ssp/{ssp_id}")
    logged_in_user.get(f"/ssp/{ssp_id}")

    with ssp_app.app_context():
        events = AuditLog.query.filter_by(event_type="ssp_interconnections_reconciled").all()
        assert len(events) == 1
        assert events[0].payload == {"added": ["New"], "adopted": ["Kept"]}


def test_seed_controls_from_risks(ssp_app, logged_in_user):
    """Controls linked to Risk items are seeded into SSPControlEntry on creation."""
    with ssp_app.app_context():
        from scaffold.apps.risk.models import Risk, RiskImpact, RiskChance, RiskTreatmentOption

        scope = ContextScope(name="Control Test System", risk_assessment_human=True)
        component = Component(name="Web App", context_scope=scope)
        control = Control(domain="AC-1 Access Control Policy", section="Access Control")
        risk = Risk(
            title="Unauthorized Access",
            description="Risk of unauthorized access",
            impact=RiskImpact.MODERATE,
            chance=RiskChance.POSSIBLE,
            treatment=RiskTreatmentOption.MITIGATE,
        )
        risk.components.append(component)
        risk.controls.append(control)
        db.session.add_all([scope, component, control, risk])
        db.session.commit()
        scope_id = scope.id

    logged_in_user.post(f"/ssp/create/{scope_id}", follow_redirects=True)

    with ssp_app.app_context():
        ssp = SSPlan.query.filter_by(context_scope_id=scope_id).first()
        assert ssp is not None
        entry_controls = [e.control.domain for e in ssp.control_entries]
        assert "AC-1 Access Control Policy" in entry_controls


def test_ssp_pdf_export(ssp_app, scope_with_ssp, logged_in_user):
    """The export route renders the print view; the default format is HTML (``?format=pdf`` converts)."""
    _, ssp_id = scope_with_ssp
    resp = logged_in_user.get(f"/ssp/{ssp_id}/export/pdf")
    assert resp.status_code == 200
    assert "html" in resp.content_type


# --- POA&M Jira-first (Task 8; decision 20261118-1510) -------------------------


def _poam_payload(**data):
    payload = {"weakness_description": "Missing MFA on admin portal", "status": "open", "save_item": "1"}
    payload.update(data)
    return payload


def test_poam_item_with_only_weakness_status_and_jira_link(ssp_app, scope_with_ssp, logged_in_user):
    from scaffold.apps.ssp.models import POAMItem

    _, ssp_id = scope_with_ssp
    jira = "https://jira.example.com/browse/SEC-42"
    resp = logged_in_user.post(f"/ssp/{ssp_id}/poam/add", data=_poam_payload(jira_url=jira))
    assert resp.status_code == 302

    with ssp_app.app_context():
        item = POAMItem.query.filter_by(ssp_id=ssp_id).one()
        assert (item.jira_url, item.point_of_contact, item.scheduled_completion) == (jira, None, None)

    link = f'href="{jira}" target="_blank" rel="noopener noreferrer"'
    assert link in logged_in_user.get(f"/ssp/{ssp_id}/poam").get_data(as_text=True)
    assert link in logged_in_user.get(f"/ssp/{ssp_id}").get_data(as_text=True)
    assert jira in logged_in_user.get(f"/ssp/{ssp_id}/export/pdf").get_data(as_text=True)


@pytest.mark.parametrize("bad", ["ftp://jira.example.com/SEC-1", "javascript:alert(1)", "jira/SEC-1", "http://["])
def test_poam_jira_link_must_be_http(ssp_app, scope_with_ssp, logged_in_user, bad):
    from scaffold.apps.ssp.models import POAMItem

    _, ssp_id = scope_with_ssp
    resp = logged_in_user.post(f"/ssp/{ssp_id}/poam/add", data=_poam_payload(jira_url=bad))

    assert resp.status_code == 200
    with ssp_app.app_context():
        assert POAMItem.query.filter_by(ssp_id=ssp_id).count() == 0


def test_poam_details_open_only_when_used(ssp_app, scope_with_ssp, logged_in_user):
    from scaffold.apps.ssp.models import POAMItem, POAMMilestone

    _, ssp_id = scope_with_ssp
    logged_in_user.post(f"/ssp/{ssp_id}/poam/add", data=_poam_payload())
    with ssp_app.app_context():
        item_id = POAMItem.query.filter_by(ssp_id=ssp_id).one().id
    url = f"/ssp/{ssp_id}/poam/{item_id}/edit"

    page = logged_in_user.get(url).get_data(as_text=True)
    assert 'id="poam-details" class="rounded-lg border border-[var(--color-border)] px-4 py-3">' in page

    logged_in_user.post(url, data={"ms-description": "Enable MFA", "add_milestone": "1"})
    with ssp_app.app_context():
        assert POAMMilestone.query.filter_by(item_id=item_id).count() == 1
    page = logged_in_user.get(url).get_data(as_text=True)
    assert 'id="poam-details" class="rounded-lg border border-[var(--color-border)] px-4 py-3" open>' in page


def test_poam_purpose_intro_shown(ssp_app, scope_with_ssp, logged_in_user):
    _, ssp_id = scope_with_ssp
    intro = "The POA&amp;M is used to steer and monitor improvements to the system described in this plan."

    for url in (f"/ssp/{ssp_id}/poam", f"/ssp/{ssp_id}/poam/add", f"/ssp/{ssp_id}"):
        assert intro in logged_in_user.get(url).get_data(as_text=True), url


# --- Risks with ticket links in the POA&M (decision 20261207-0955) --------------

_TICKETS = ("https://jira.example.com/browse/SEC-1", "https://github.com/org/repo/issues/2")


def _add_risk(*scope_ids, title="Unpatched server", urls=_TICKETS, **fields):
    """Add a risk with one component per given scope id."""
    from scaffold.apps.risk.models import Risk, RiskChance, RiskImpact, RiskTicketLink

    risk = Risk(title=title, description="d", impact=RiskImpact.MAJOR, chance=RiskChance.LIKELY, **fields)
    risk.components = [Component(name=f"Component {i}", context_scope_id=sid) for i, sid in enumerate(scope_ids)]
    risk.ticket_links = [RiskTicketLink(label="Ticket", url=url, sort_order=i) for i, url in enumerate(urls)]
    db.session.add(risk)
    db.session.commit()
    return risk


def _poam_page(client, ssp_id):
    response = client.get(f"/ssp/{ssp_id}/poam")
    assert response.status_code == 200
    return response.get_data(as_text=True)


def _poam_counts(page):
    """Return the total, open and completed counts."""
    return [int(n) for n in re.findall(r'<p class="text-2xl font-bold [^"]*">(\d+)</p>', page)][:3]


def test_poam_shows_risk_with_ticket_links(ssp_app, scope_with_ssp, logged_in_user):
    scope_id, ssp_id = scope_with_ssp
    owner = User(email="owner@example.com", first_name="Robin", last_name="Owner", status=UserStatus.ACTIVE)
    owner.set_password(_PASSWORD)
    # Two components in the same scope must still give one row.
    risk = _add_risk(scope_id, scope_id, treatment_owner=owner, treatment_due_date=date(2027, 1, 15))

    page = _poam_page(logged_in_user, ssp_id)

    assert page.count("Unpatched server") == 1
    for url in _TICKETS:
        assert f'href="{url}" target="_blank" rel="noopener noreferrer"' in page
    for text in ("Robin Owner", "2027-01-15", ">Risk</span>", f'href="/risk/{risk.id}/edit"'):
        assert text in page
    assert "No POA&amp;M items yet." not in page


def test_poam_shows_risk_in_every_plan_it_belongs_to(ssp_app, scope_with_ssp, logged_in_user):
    scope_id, ssp_id = scope_with_ssp
    other = ContextScope(name="Other System", operational_status="operational")
    db.session.add(other)
    db.session.commit()
    logged_in_user.post(f"/ssp/create/{other.id}")
    other_ssp_id = SSPlan.query.filter_by(context_scope_id=other.id).one().id
    _add_risk(scope_id, other.id, title="Shared risk")
    _add_risk(other.id, title="Only in other")

    page, other_page = _poam_page(logged_in_user, ssp_id), _poam_page(logged_in_user, other_ssp_id)

    assert "Shared risk" in page and "Shared risk" in other_page
    assert "Only in other" not in page and "Only in other" in other_page


def test_poam_hides_closed_risks_and_risks_without_links(ssp_app, scope_with_ssp, logged_in_user):
    scope_id, ssp_id = scope_with_ssp
    _add_risk(scope_id, title="Closed risk", closed_at=datetime.now(UTC))
    _add_risk(scope_id, title="No tickets", urls=())

    page = _poam_page(logged_in_user, ssp_id)

    assert "Closed risk" not in page and "No tickets" not in page
    assert "No POA&amp;M items yet." in page


def test_poam_counts_include_risks(ssp_app, scope_with_ssp, logged_in_user):
    scope_id, ssp_id = scope_with_ssp
    logged_in_user.post(f"/ssp/{ssp_id}/poam/add", data=_poam_payload())
    _add_risk(scope_id, title="Open risk")
    assert _poam_counts(_poam_page(logged_in_user, ssp_id)) == [2, 2, 0]

    _add_risk(scope_id, title="Mitigated risk", mitigated_at=datetime.now(UTC))
    page = _poam_page(logged_in_user, ssp_id)

    assert _poam_counts(page) == [3, 2, 1]
    assert ">Completed</span>" in page.split("Mitigated risk")[1].split("</tr>")[0]
    assert ">Open</span>" in page.split("Open risk")[1].split("</tr>")[0]


@pytest.mark.parametrize("bad", ["javascript:alert(1)", "http://["])
def test_poam_shows_unsafe_ticket_link_as_text(ssp_app, scope_with_ssp, logged_in_user, bad):
    scope_id, ssp_id = scope_with_ssp
    _add_risk(scope_id, urls=(bad,))

    page = _poam_page(logged_in_user, ssp_id)

    assert bad in page
    assert f'href="{bad}"' not in page


@pytest.mark.parametrize("stored_item", [False, True])
@pytest.mark.parametrize(("path", "clickable"), [("", True), ("/export/pdf", False)])
def test_plan_and_export_show_risks_with_ticket_links(
    ssp_app, scope_with_ssp, logged_in_user, path, clickable, stored_item
):
    scope_id, ssp_id = scope_with_ssp
    if stored_item:
        logged_in_user.post(f"/ssp/{ssp_id}/poam/add", data=_poam_payload())
    owner = User(email="owner@example.com", first_name="Robin", last_name="Owner", status=UserStatus.ACTIVE)
    owner.set_password(_PASSWORD)
    unsafe = ("javascript:alert(1)", "http://[")
    _add_risk(scope_id, urls=_TICKETS + unsafe, treatment_owner=owner, treatment_due_date=date(2027, 1, 15))
    _add_risk(scope_id, title="Mitigated risk", mitigated_at=datetime.now(UTC))

    response = logged_in_user.get(f"/ssp/{ssp_id}{path}")
    assert response.status_code == 200
    page = response.get_data(as_text=True)

    row = page.split("Unpatched server")[1].split("</tr>")[0]
    for text in (*_TICKETS, *unsafe, "Robin Owner", "2027-01-15", ">Open</span>"):
        assert text in row
    assert row.count("href=") == (len(_TICKETS) if clickable else 0)
    assert ">Completed</span>" in page.split("Mitigated risk")[1].split("</tr>")[0]
    assert page.count(">Risk</span>") == 2
    assert ("Missing MFA on admin portal" in page) is stored_item
    assert "No POA&amp;M items recorded." not in page
    if not path:  # the export has no counts
        counts = re.findall(r'<p class="text-lg font-bold [^"]*">(\d+)</p>\s*<p[^>]*>(?:Total|Open|Completed)', page)
        assert counts == (["3", "2", "1"] if stored_item else ["2", "1", "1"])
